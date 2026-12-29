import gzip
import json
from collections.abc import Callable
from datetime import datetime
from http.client import HTTPMessage
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request

import fundingkit as fk
import pytest
from hypothesis import given
from hypothesis import strategies as st

FIX = Path(__file__).resolve().parents[3] / "fixtures" / "data"
HOUR = 3_600_000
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
    # Every cassette pins the recorder's settled rows (dataset/<venue>/2026-12.jsonl) for its window.
    expected = tape["recorder"]
    assert [(r.timestamp, r.rate, r.interval_ms) for r in records] == [
        (x["timestamp"], x["rate"], x["intervalMs"]) for x in expected
    ]
    # Unit safety: the per-hour value of each record equals what the core gives for the raw wire
    # string at the venue's documented interval (BTC: 8h on Binance/Bybit/OKX, 1h on HL/dYdX).
    raw = {t: x for t, x in _settlements(venue)}
    documented = "1h" if venue in ("hyperliquid", "dydx") else "8h"
    field = {"okx": "realizedRate", "dydx": "rate"}.get(venue, "fundingRate")
    for r in records:
        core = fk.to_interval(fk.normalize(float(raw[r.timestamp][field]), "decimal", documented), "1h")
        assert fk.to_interval(fk.Rate(r.rate, r.interval_ms), "1h") == core


@pytest.mark.parametrize("venue", SYMBOLS)
def test_recorded_snapshots_and_stream(venue: str):
    import runpy

    probe = runpy.run_path(str(FIX.parents[1] / "tools/parity/data_probe.py"))
    observed = probe["replay"](venue)
    for rows in observed.values():
        assert rows and all(fk.schema.FundingRate.from_dict(r).symbol == SYMBOLS[venue] for r in rows)


def _settlements(venue: str) -> list[tuple[int, dict[str, Any]]]:
    """Recorded history rows keyed by settlement time, ascending."""
    h: Any = fixture(venue)["history"]
    rows = cast(
        list[dict[str, Any]],
        h if isinstance(h, list) else h.get("result", {}).get("list") or h.get("data") or h["historicalFunding"],
    )
    key = {"hyperliquid": "time", "binance": "fundingTime", "bybit": "fundingRateTimestamp", "okx": "fundingTime"}

    def stamp(x: dict[str, Any]) -> int:
        if venue == "dydx":
            return round(datetime.fromisoformat(str(x["effectiveAt"]).replace("Z", "+00:00")).timestamp() * 1000)
        return int(x[key[venue]])

    return sorted(((stamp(x), x) for x in rows), key=lambda p: p[0])


def _server(
    venue: str, rows: list[tuple[int, dict[str, Any]]], cap: int
) -> tuple[Callable[..., Any], list[dict[str, Any] | None]]:
    """Each venue's cursor rule, as checked against live responses on 2026-12-12:
    Binance/Bybit endTime and dYdX effectiveBeforeOrAt are inclusive, OKX `after` is exclusive,
    Hyperliquid start/end are inclusive and pages hold at most 500 rows. Binance and Hyperliquid
    return ascending pages, Bybit/OKX/dYdX newest first."""
    calls: list[dict[str, Any] | None] = []

    def request(path: str, body: dict[str, Any] | None = None, **q: Any) -> Any:
        calls.append(q or body)
        if venue == "hyperliquid":
            assert body is not None
            return [x for t, x in rows if body["startTime"] <= t <= body["endTime"]][:500]
        if venue == "binance":
            return [x for t, x in rows if t <= q["endTime"]][-min(cap, q["limit"]) :]
        if venue == "dydx":
            upto = round(datetime.fromisoformat(q["effectiveBeforeOrAt"]).timestamp() * 1000)
            older = [x for t, x in reversed(rows) if t <= upto]
        elif venue == "bybit":
            older = [x for t, x in reversed(rows) if t <= q["endTime"]]
        else:
            older = [x for t, x in reversed(rows) if t < q["after"]]
        page = older[: min(cap, q["limit"])]
        return {"bybit": {"result": {"list": page}}, "okx": {"data": page}, "dydx": {"historicalFunding": page}}[venue]

    return request, calls


@pytest.mark.parametrize("venue", SYMBOLS)
@given(a=st.integers(-2, 102), b=st.integers(-2, 102), cap=st.integers(1, 7))
def test_paginated_windows(venue: str, a: int, b: int, cap: int):
    rows = _settlements(venue)
    times = [t for t, _ in rows]

    # Window edges on, between and beyond recorded settlements, including before the first one
    # (the venue's listing, as far as this server knows).
    def edge(i: int) -> int:
        i = max(-2, min(i, 2 * len(times)))
        return times[0] - 7 if i < 0 else times[-1] + 7 if i // 2 >= len(times) else times[i // 2] + (i % 2)

    start, end = sorted((edge(a), edge(b)))
    request, _ = _server(venue, rows, cap)
    got = fk.data.adapter(venue, request=request).history(SYMBOLS[venue], start, end)
    want = [i for i, t in enumerate(times) if start <= t < end]
    assert [r.timestamp for r in got] == [times[i] for i in want]  # no gaps, no duplicates, ascending
    for r, i in zip(got, want):
        if venue in ("hyperliquid", "dydx"):
            assert r.interval_ms == HOUR
        else:
            gap = times[i] - times[i - 1] if i else times[1] - times[0]
            assert r.interval_ms == round(gap / 60000) * 60000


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


@pytest.mark.parametrize("venue", ["okx", "bybit", "hyperliquid"])
def test_stream_keepalive_and_bare_text_frames(venue: str, monkeypatch: pytest.MonkeyPatch):
    """Venues close idle sockets (OKX: code 4004 after 30 s), so the stream must send the
    documented keepalive; OKX answers with a bare "pong" that is not JSON."""
    import asyncio
    from contextlib import asynccontextmanager

    payload, _ = fk.data.KEEPALIVE[venue]
    monkeypatch.setitem(fk.data.KEEPALIVE, venue, (payload, 0.01))
    tape: dict[str, Any] = json.loads((FIX / f"{venue}-ws.json").read_bytes())
    frames: list[Any] = tape["frames"]
    data_frame = next(
        f
        for f in frames
        if not isinstance(f, str) and "data" in f and f.get("channel") not in ("pong", "subscriptionResponse")
    )
    sent: list[str] = []

    class Socket:
        async def send(self, message: str):
            sent.append(message)

        async def __aiter__(self):
            while sent.count(payload) < 2:
                await asyncio.sleep(0.005)
            yield "pong"
            yield json.dumps(data_frame)

    @asynccontextmanager
    async def connect(url: str, **kwargs: Any):
        yield Socket()

    async def first():
        stream = fk.data.adapter(venue, clock=lambda: tape["time"]).stream(SYMBOLS[venue])
        try:
            return await asyncio.wait_for(anext(stream), 5)
        finally:
            await stream.aclose()

    monkeypatch.setattr("websockets.asyncio.client.connect", connect)
    record = asyncio.run(first())
    assert record.symbol == SYMBOLS[venue] and sent.count(payload) >= 2


@pytest.mark.parametrize("status", [403, 451])
def test_public_client_identifies_itself_and_does_not_retry_denials(monkeypatch: pytest.MonkeyPatch, status: int):
    calls: list[Request] = []

    def deny(request: Request, timeout: int) -> None:
        calls.append(request)
        raise HTTPError(request.full_url, status, "Denied", HTTPMessage(), None)

    monkeypatch.setattr(fk.data, "urlopen", deny)
    with pytest.raises(HTTPError) as failure:
        fk.data.adapter("bybit").current_rates("BTCUSDT")
    assert failure.value.code == status
    assert len(calls) == 1
    assert calls[0].get_header("User-agent") == "fundingkit/0.1"
