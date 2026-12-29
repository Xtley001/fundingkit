import json
from pathlib import Path

from fundingkit.data import from_ccxt

# A recorded ccxt.binanceusdm() session. With ccxt installed, pass the real exchange instead:
#   import ccxt; bridge = from_ccxt(ccxt.binanceusdm())
tape = json.loads(Path("fixtures/ccxt/binance.json").read_text())


class Recorded:
    id = "binance"

    def market(self, symbol):
        return tape["market"]

    def fetch_funding_rate(self, symbol):
        return tape["current"]

    def fetch_funding_rates(self):
        return tape["bulk"]

    def fetch_funding_rate_history(self, symbol, since=None, limit=100):
        rows = tape["history"]
        return rows[-limit:] if since is None else [x for x in rows if x["timestamp"] >= since][:limit]


bridge = from_ccxt(Recorded())
(now,) = bridge.current_rates("BTC/USDT:USDT")
print(now.venue, now.symbol, now.rate, now.interval_ms, now.predicted)
h = tape["history"]
rows = bridge.history("BTC/USDT:USDT", h[1]["timestamp"], h[-1]["timestamp"])
print(len(rows), rows[0].interval_ms, rows[0].predicted)
