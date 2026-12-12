"""Replay source payloads through the Python public adapter, reading no network."""

import gzip
import json
from pathlib import Path

from fundingkit import data

FIX = Path(__file__).resolve().parents[2] / "fixtures/data"
SYMBOLS = dict(
    hyperliquid="BTC",
    binance="BTCUSDT",
    bybit="BTCUSDT",
    okx="BTC-USDT-SWAP",
    dydx="BTC-USD",
)


def replay(venue):
    symbol = SYMBOLS[venue]
    history = json.loads((FIX / f"{venue}.json").read_bytes())
    current = json.loads(
        gzip.decompress((FIX / f"{venue}-current.json.gz").read_bytes())
    )
    stream = json.loads((FIX / f"{venue}-ws.json").read_bytes())

    def request(path, body=None, **params):
        for call in [*current["calls"], history]:
            if (path, body, params) == (call["path"], call["body"], call["params"]):
                return call.get("response", call.get("history"))
        raise AssertionError((path, body, params))

    clock = current["time"]
    adapter = data.adapter(venue, request=request, clock=lambda: clock)
    rates = adapter.current_rates(symbol)
    settled = adapter.history(symbol, history["start"], history["end"])
    clock = stream["time"]
    state = {}
    frames = [
        adapter._frame(symbol, msg, rates[0].interval_ms, state)
        for msg in stream["frames"]
    ]
    return {
        k: [x.to_dict() for x in rows if x is not None]
        for k, rows in dict(current=rates, history=settled, stream=frames).items()
    }


if __name__ == "__main__":
    print(json.dumps({venue: replay(venue) for venue in SYMBOLS}))
