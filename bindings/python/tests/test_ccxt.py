import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fundingkit.data import from_ccxt

@pytest.mark.parametrize("venue", ["binance","bybit","okx"])
def test_ccxt_recording(venue):
    tape = json.loads((Path(__file__).resolve().parents[3]/"fixtures/ccxt"/f"{venue}.json").read_bytes())
    m, current, history = tape["market"], tape["current"], tape["history"]
    exchange = SimpleNamespace(id=venue, market=lambda s: m, fetch_funding_rate=lambda s: current,
        fetch_funding_rates=lambda: {m["symbol"]:current}, fetch_funding_rate_history=lambda s, since=None, limit=None:
            [x for x in history if since is None or x["timestamp"] >= since][-limit:] if since is None else
            [x for x in history if x["timestamp"] >= since][:limit])
    bridge = from_ccxt(exchange)
    for result in [bridge.current_rates(), bridge.current_rates(m["symbol"])]:
        row, = result
        assert (row.symbol,row.rate,row.interval_ms) == (m["id"],current["fundingRate"],28800000)
    rows = bridge.history(m["symbol"],history[1]["timestamp"],history[-1]["timestamp"])
    assert [(r.timestamp,r.rate) for r in rows] == [(x["timestamp"],x["fundingRate"]) for x in history[1:-1]]
