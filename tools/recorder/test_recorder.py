"""Offline recorder tests: no network. Run with pytest."""
import http.client
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapters
import contract
import record
import transport
from drift import report
from store import Store

HOUR = 3_600_000
T0 = 1_796_947_200_000  # 2026-12-11T00:00:00Z


def row(ts, predicted=False, rate=0.0001, symbol="BTC", venue="hyperliquid", **extra):
    return dict(venue=venue, symbol=symbol, base=symbol, quote="USD", rate=rate, intervalMs=HOUR,
                timestamp=ts, predicted=predicted, **extra)


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def test_store_is_idempotent_and_resumes_from_checkpoint(tmp_path):
    store = Store(tmp_path, "hyperliquid")
    assert store.append([row(T0), row(T0 + HOUR)]) == 2
    assert store.append([row(T0), row(T0 + HOUR), row(T0 + 2 * HOUR)]) == 1
    assert store.last("BTC") == T0 + 2 * HOUR
    # A prediction at the same timestamp is a different observation.
    assert store.append([row(T0, predicted=True)]) == 1
    store.db.close()
    assert len(lines(tmp_path / "hyperliquid" / "2026-12.jsonl")) == 4


def test_store_truncates_an_uncommitted_tail_after_a_crash(tmp_path):
    store = Store(tmp_path, "hyperliquid")
    store.append([row(T0)])
    store.db.close()
    partition = tmp_path / "hyperliquid" / "2026-12.jsonl"
    with partition.open("ab") as out:
        out.write(b'{"half a row')
    Store(tmp_path, "hyperliquid").db.close()
    assert len(lines(partition)) == 1


def test_store_refuses_a_partition_shorter_than_its_committed_offset(tmp_path):
    store = Store(tmp_path, "hyperliquid")
    store.append([row(T0), row(T0 + HOUR)])
    store.db.close()
    partition = tmp_path / "hyperliquid" / "2026-12.jsonl"
    partition.write_bytes(partition.read_bytes()[:10])
    with pytest.raises(IOError):
        Store(tmp_path, "hyperliquid")


def test_store_rejects_rows_for_another_venue_or_without_interval(tmp_path):
    store = Store(tmp_path, "hyperliquid")
    with pytest.raises(ValueError):
        store.append([row(T0, venue="okx")])
    with pytest.raises(ValueError):
        store.append([dict(row(T0), intervalMs=0)])
    store.db.close()


def test_a_symbol_issue_is_reported_and_does_not_stop_the_venue(tmp_path, monkeypatch, capsys):
    def adapter(client, last):
        yield [row(T0, symbol="BTC")]
        yield adapters.Issue("ETH", "HTTP 400")
        yield [row(T0, symbol="SOL")]
    monkeypatch.setitem(record.ADAPTERS, "hyperliquid", adapter)
    result = record.collect("hyperliquid", tmp_path, 5, client=object())
    assert result["status"] == "ok" and result["added"] == 2 and result["issues"] == 1
    assert "ETH: HTTP 400" in result["firstIssues"][0]
    assert json.loads(capsys.readouterr().out.strip())["added"] == 2


class Cassette:
    """Replays recorded-shape responses keyed by request type; records every call."""

    def __init__(self, now):
        self.now = now
        self.calls = []

    def __call__(self, path, body=None, **params):
        self.calls.append(body["type"])
        if body["type"] == "perpDexs":
            return [None]
        if body["type"] == "metaAndAssetCtxs":
            return [{"universe": [{"name": "BTC"}, {"name": "OLD", "isDelisted": True}]},
                    [{"funding": "0.0000125", "markPx": "90000", "oraclePx": "89990", "premium": "0.0001",
                      "openInterest": "10"}, {"funding": "0", "markPx": "1", "oraclePx": "1", "premium": "0",
                                              "openInterest": "0"}]]
        if body["type"] == "fundingHistory":
            start, stop = body["startTime"], body["endTime"]
            first = -(-start // HOUR) * HOUR
            return [{"coin": "BTC", "fundingRate": "0.0000125", "premium": "0.0002", "time": t}
                    for t in range(first, stop + 1, HOUR)]
        raise AssertionError(body)


def test_hyperliquid_adapter_records_forecasts_and_history_then_resumes(tmp_path, monkeypatch):
    now = T0 + 5 * HOUR + 123
    monkeypatch.setattr(adapters, "now", lambda: now)
    client = Cassette(now)
    first = record.collect("hyperliquid", tmp_path, 5, client=client)
    assert first["status"] == "ok" and first["issues"] == 0
    rows = lines(tmp_path / "hyperliquid" / "2026-12.jsonl")
    forecast = [r for r in rows if r["predicted"]]
    settled = [r for r in rows if not r["predicted"]]
    assert [r["symbol"] for r in forecast] == ["BTC"]  # delisted assets are skipped
    assert forecast[0]["nextFundingTime"] == T0 + 6 * HOUR
    assert forecast[0]["openInterestUsd"] == 900000.0
    assert settled and all(r["intervalMs"] == HOUR for r in settled)
    assert max(r["timestamp"] for r in settled) == T0 + 5 * HOUR
    # Second pass: settlements resume after the checkpoint, nothing duplicated.
    second = record.collect("hyperliquid", tmp_path, 5, client=Cassette(now))
    assert second["added"] == 0  # the forecast has the same timestamp, so it is a duplicate too


def test_drift_matches_last_pre_settlement_prediction():
    rows = [
        row(T0 - 600_000, predicted=True, rate=0.0002, nextFundingTime=T0),
        row(T0 - 60_000, predicted=True, rate=0.00015, nextFundingTime=T0),
        row(T0 + 1_000, predicted=True, rate=0.9, nextFundingTime=T0),  # after settlement: ignored
        row(T0 + 37, rate=0.0001),  # a few ms of matching-engine delay
        row(T0 + HOUR, rate=0.0001),  # no prediction for this one
    ]
    out = report(rows)
    assert out["matched"] == 1 and out["settlements"] == 2
    assert out["bias"] == pytest.approx(0.00005) and out["mae"] == pytest.approx(0.00005)


def test_client_moves_to_the_alternate_bybit_host_on_a_network_failure(monkeypatch):
    seen = []

    class Connection:
        def __init__(self, host, timeout):
            self.host = host

        def request(self, method, target, payload, headers):
            seen.append(self.host)
            if self.host == "api.bybit.com":
                raise OSError("getaddrinfo failed")

        def getresponse(self):
            class Response:
                status = 200

                def read(self):
                    return b'{"retCode": 0, "result": {}}'

                def getheader(self, name, default):
                    return default
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    monkeypatch.setattr(transport.time, "sleep", lambda s: None)
    client = transport.Client("bybit", 5)
    assert client("/v5/market/time") == {"retCode": 0, "result": {}}
    assert seen == ["api.bybit.com", "api.bytick.com"]
    assert client.base == "https://api.bytick.com"


def test_contract_reports_adapter_issue(monkeypatch):
    issue = adapters.Issue("BTCUSDT", "HTTP 451")
    monkeypatch.setitem(adapters.ADAPTERS, "binance", lambda *_: iter([issue]))
    with pytest.raises(RuntimeError, match="binance.*BTCUSDT.*HTTP 451"):
        contract.check("binance")


def test_contract_requires_both_observation_types(monkeypatch):
    settled = row(T0)
    predicted = row(T0, predicted=True, nextFundingTime=T0 + HOUR)
    monkeypatch.setitem(adapters.ADAPTERS, "hyperliquid", lambda *_: iter([[settled]]))
    with pytest.raises(ValueError, match="missing prediction"):
        contract.check("hyperliquid")
    monkeypatch.setitem(adapters.ADAPTERS, "hyperliquid", lambda *_: iter([[settled], [predicted]]))
    contract.check("hyperliquid")
