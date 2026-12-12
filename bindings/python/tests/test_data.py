import gzip
import json
from pathlib import Path
from typing import Any

import fundingkit as fk
import pytest
from hypothesis import given
from hypothesis import strategies as st

FIX = Path(__file__).resolve().parents[3] / "fixtures" / "data"
SYMBOLS = {"hyperliquid": "BTC", "binance": "BTCUSDT", "okx": "BTC-USDT-SWAP", "bybit": "BTCUSDT", "dydx": "BTC-USD"}


def fixture(venue: str) -> dict[str, Any]:
    return json.loads((FIX / (venue + ".json")).read_text())


@pytest.mark.parametrize("venue", SYMBOLS)
def test_recorded_history(venue: str):
    tape = fixture(venue)

    def request(path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        return tape["history"]

    records = fk.data.adapter(venue, request=request).history(SYMBOLS[venue], tape["start"], tape["end"])
    assert records and all(isinstance(r, fk.schema.FundingRate) for r in records)
    times = [r.timestamp for r in records]
    assert times == sorted(set(times))
    if venue in ("binance", "hyperliquid"):
        expected = tape["recorder"]
        assert [(r.timestamp, r.rate, r.interval_ms) for r in records] == [
            (x["timestamp"], x["rate"], x["intervalMs"]) for x in expected
        ]
        for r, x in zip(records, expected):
            hourly = fk.to_interval(fk.normalize(r.rate, "decimal", r.interval_ms), "1h")
            assert hourly == fk.to_interval(fk.Rate(x["rate"], x["intervalMs"]), "1h")


@pytest.mark.parametrize("venue", SYMBOLS)
def test_recorded_snapshots_and_stream(venue: str):
    import runpy

    probe = runpy.run_path(str(FIX.parents[1] / "tools/parity/data_probe.py"))
    observed = probe["replay"](venue)
    for rows in observed.values():
        assert rows and all(fk.schema.FundingRate.from_dict(r).symbol == SYMBOLS[venue] for r in rows)


@given(st.integers(0, 99), st.integers(0, 99), st.integers(1, 7))
def test_paginated_binance_windows(a: int, b: int, limit: int):
    tape = fixture("binance")
    settlements = sorted(tape["history"], key=lambda x: x["fundingTime"])
    times = [x["fundingTime"] for x in settlements]
    start, end = sorted((times[max(1, a)], times[max(1, b)]))

    def request(path: str, body: dict[str, Any] | None = None, **params: Any):
        assert path == tape["path"] and params["symbol"] == "BTCUSDT"
        return [x for x in settlements if x["fundingTime"] <= params["endTime"]][-limit:]

    rows = fk.data.adapter("binance", request=request).history("BTCUSDT", start, end)
    assert [r.timestamp for r in rows] == [t for t in times if start <= t < end]


@pytest.mark.parametrize("venue", ["binance", "hyperliquid", "dydx"])
def test_bulk_current(venue: str):
    tape = json.loads(gzip.decompress((FIX / f"{venue}-bulk.json.gz").read_bytes()))

    def request(path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        if path.endswith("exchangeInfo"):
            kind = "coin" if path.startswith("https:") else "usd"
            return json.loads(gzip.decompress((FIX / f"binance-{kind}-markets.json.gz").read_bytes()))
        return next(c["response"] for c in tape["calls"] if (c["path"], c["body"], c["params"]) == (path, body, params))

    rows = fk.data.adapter(venue, request=request).current_rates()
    assert len(rows) > 10 and len({r.symbol for r in rows}) == len(rows)
    if venue == "hyperliquid":
        assert any(":" in r.symbol for r in rows)
    if venue == "binance":
        assert any(r.symbol == "BTCUSD_PERP" and r.base == "BTC" for r in rows)
