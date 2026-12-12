"""Live L5 read-only smoke check for each public adapter."""

import asyncio
import sys
import time

from fundingkit import data

SYMBOLS = {"hyperliquid": "BTC", "binance": "BTCUSDT", "bybit": "BTCUSDT", "okx": "BTC-USDT-SWAP", "dydx": "BTC-USD"}


async def main(venue):
    symbol = SYMBOLS[venue]
    adapter = data.adapter(venue)
    now = time.time_ns() // 1_000_000
    current = adapter.current_rates(symbol)
    history = adapter.history(symbol, now - 86_400_000, now)
    stream = adapter.stream(symbol)
    try:
        frame = await asyncio.wait_for(anext(stream), timeout=180)
    finally:
        await stream.aclose()
    for rows in (current, history, [frame]):
        assert rows and all(x.venue == venue and x.symbol == symbol and x.interval_ms > 0 for x in rows)
    print(venue, len(current), len(history), frame.timestamp)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
