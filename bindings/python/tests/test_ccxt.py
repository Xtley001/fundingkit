import json
from pathlib import Path
from typing import Any

import pytest
from fundingkit.data import from_ccxt


@pytest.mark.parametrize("venue", ["binance", "bybit", "okx"])
def test_ccxt_recording(venue: str):
    tape = json.loads((Path(__file__).resolve().parents[3] / "fixtures/ccxt" / f"{venue}.json").read_bytes())
    m, current, history = tape["market"], tape["current"], tape["history"]

    class Replay:
        id = venue

        def market(self, symbol: str):
            assert symbol == m["symbol"]
            return m

        def fetch_funding_rate(self, symbol: str):
            assert symbol == m["symbol"]
            return current

        def fetch_funding_rates(self):
            return tape["bulk"]

        def fetch_funding_rate_history(
            self, symbol: str, since: int | None = None, limit: int = 100
        ) -> list[dict[str, Any]]:
            assert symbol == m["symbol"]
            return history[-limit:] if since is None else [x for x in history if x["timestamp"] >= since][:limit]

    bridge = from_ccxt(Replay())
    for result, expected in [
        (bridge.current_rates(), tape["bulk"][m["symbol"]]),
        (bridge.current_rates(m["symbol"]), current),
    ]:
        (row,) = result
        assert (row.symbol, row.rate, row.interval_ms) == (m["id"], expected["fundingRate"], 28800000)
    rows = bridge.history(m["symbol"], history[1]["timestamp"], history[-1]["timestamp"])
    assert [(r.timestamp, r.rate) for r in rows] == [(x["timestamp"], x["fundingRate"]) for x in history[1:-1]]
