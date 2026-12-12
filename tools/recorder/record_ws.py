"""Record a public funding WebSocket session as a replay cassette for the data adapters.

Uses the adapter's own URL, subscription and keepalive, so the cassette shows exactly what
the adapter sends and what the venue answers. Non-JSON frames (OKX's bare "pong") are kept
as strings.

    python tools/recorder/record_ws.py okx BTC-USDT-SWAP 90 fixtures/data/okx-ws.json
"""

import argparse
import asyncio
import json
import time
from pathlib import Path

from fundingkit.data import KEEPALIVE, _subscription  # pyright: ignore[reportPrivateUsage]
from websockets.asyncio.client import connect


async def record(venue: str, symbol: str, seconds: float, url_index: int = 0) -> dict:
    urls, sub = _subscription(venue, symbol)
    url = urls[url_index]
    frames: list = []
    sent: list = []
    started = time.time_ns() // 1_000_000
    async with connect(url, max_size=16_000_000) as ws:
        if sub:
            await ws.send(json.dumps(sub))
        keepalive = KEEPALIVE.get(venue)

        async def ping():
            while keepalive:
                await asyncio.sleep(keepalive[1])
                await ws.send(keepalive[0])
                sent.append({"atMs": time.time_ns() // 1_000_000 - started, "payload": keepalive[0]})

        pinger = asyncio.create_task(ping())
        deadline = time.monotonic() + seconds
        try:
            while (left := deadline - time.monotonic()) > 0:
                try:
                    message = await asyncio.wait_for(ws.recv(), timeout=left)
                except TimeoutError:
                    break
                text = message if isinstance(message, str) else message.decode()
                try:
                    frames.append(json.loads(text))
                except ValueError:
                    frames.append(text)
        finally:
            pinger.cancel()
    return {
        "url": url,
        "subscription": sub,
        "time": started,
        "recordedSeconds": seconds,
        "keepaliveSent": sent,
        "frames": frames,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("venue")
    parser.add_argument("symbol")
    parser.add_argument("seconds", type=float)
    parser.add_argument("out", type=Path)
    parser.add_argument("--url-index", type=int, default=0, help="alternate host, e.g. 1 for Bybit's bytick.com")
    args = parser.parse_args()
    tape = asyncio.run(record(args.venue, args.symbol, args.seconds, args.url_index))
    args.out.write_text(json.dumps(tape, separators=(",", ":")) + "\n")
    kinds = {type(f).__name__ if not isinstance(f, dict) else "json" for f in tape["frames"]}
    print(args.venue, len(tape["frames"]), "frames", kinds, len(tape["keepaliveSent"]), "keepalives")
