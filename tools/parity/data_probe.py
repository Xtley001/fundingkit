"""Replay source payloads through the Python public adapter, reading no network."""

import asyncio
import gzip
import json
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fundingkit import data

FIX = Path(__file__).resolve().parents[2] / "fixtures/data"
SYMBOLS = {
    "hyperliquid": "BTC",
    "binance": "BTCUSDT",
    "bybit": "BTCUSDT",
    "okx": "BTC-USDT-SWAP",
    "dydx": "BTC-USD",
}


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
    keepalive = data.KEEPALIVE.get(venue, (None,))[0]

    async def every_update():
        drained = asyncio.Event()

        class RecordedSocket:
            async def send(self, payload):
                assert (
                    payload == keepalive
                    or json.loads(payload) == stream["subscription"]
                )

            async def __aiter__(self):
                for frame in stream["frames"]:
                    # Bare-text frames (OKX "pong") reach the adapter as recorded, not JSON-encoded.
                    yield frame if isinstance(frame, str) else json.dumps(frame)
                drained.set()
                await asyncio.Event().wait()

        attempts = []

        @asynccontextmanager
        async def connect(url, **kwargs):
            attempts.append(url)
            if len(attempts) == 1:
                raise ConnectionResetError("exercise reconnect before replay")
            assert url == stream["url"]
            yield RecordedSocket()

        records = []
        with (
            patch("websockets.asyncio.client.connect", connect),
            patch("asyncio.sleep", new_callable=AsyncMock) as pause,
        ):
            async with aclosing(adapter.stream(symbol)) as it:
                done = asyncio.ensure_future(drained.wait())
                while True:
                    step = asyncio.ensure_future(anext(it))
                    await asyncio.wait(
                        [step, done], return_when=asyncio.FIRST_COMPLETED
                    )
                    if not step.done():
                        step.cancel()
                        await asyncio.gather(step, return_exceptions=True)
                        break
                    records.append(step.result())
            pause.assert_awaited_once_with(1)
        return records

    frames = asyncio.run(every_update())
    return {
        k: [x.to_dict() for x in rows if x is not None]
        for k, rows in {"current": rates, "history": settled, "stream": frames}.items()
    }


if __name__ == "__main__":
    print(json.dumps({venue: replay(venue) for venue in SYMBOLS}))
