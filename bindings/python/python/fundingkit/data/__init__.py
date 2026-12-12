"""Public perpetual funding observations. Times and half-open windows use UTC milliseconds."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from typing import Any, Protocol, cast
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .._native import normalize
from ..schema import FundingRate
from .ccxt import from_ccxt as from_ccxt

HOUR = 3_600_000
COIN = "https://dapi.binance.com/dapi/v1/"
LINEAR = "/fapi/v1/"
HOSTS = {
    "hyperliquid": ["api.hyperliquid.xyz"],
    "binance": ["fapi.binance.com"],
    "bybit": ["api.bybit.com", "api.bytick.com"],
    "okx": ["www.okx.com"],
    "dydx": ["indexer.dydx.trade"],
}


class Requester(Protocol):
    def __call__(self, path: str, body: dict[str, Any] | None = None, /, **params: Any) -> Any: ...


def _transport(venue: str) -> Requester:
    hosts = HOSTS[venue]
    preferred = 0

    def request(path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        nonlocal preferred
        for attempt in range(4):
            url = path if path.startswith(COIN) else "https://" + hosts[preferred] + path
            if params:
                url += "?" + urlencode(params)
            payload = json.dumps(body).encode() if body is not None else None
            try:
                with urlopen(Request(url, payload, {"Content-Type": "application/json"}), timeout=20) as response:
                    data = json.load(response)
                if isinstance(data, dict):
                    envelope = cast(dict[str, Any], data)
                else:
                    return data
                if str(envelope.get("retCode", envelope.get("code", 0))) != "0":
                    raise ValueError(f"{venue} {path}: {data}")
                return envelope
            except OSError:
                if attempt == 3:
                    raise
                preferred = (preferred + 1) % len(hosts)
                time.sleep(2**attempt)

    return request


def _assets(venue: str, symbol: str) -> tuple[str, str]:
    if venue == "hyperliquid":
        return symbol.split(":")[-1], "USD"
    if venue in ("okx", "dydx"):
        base, quote_currency = symbol.removesuffix("-SWAP").rsplit("-", 1)
        return base, quote_currency
    if venue == "bybit" and symbol.endswith("PERP"):
        return symbol[:-4], "USDC"
    symbol = symbol.removesuffix("_PERP")
    for suffix in ("USDT", "USDC", "USD1", "USD", "BTC", "U"):
        if symbol.endswith(suffix):
            return symbol[: -len(suffix)], suffix
    raise ValueError(f"unknown contract quote for {symbol}")


def _row(venue: str, symbol: str, raw: Any, interval: int, stamp: Any, predicted: bool, **extras: Any) -> FundingRate:
    base, currency = _assets(venue, symbol)
    rate = normalize(float(raw), "decimal", interval)
    return FundingRate.from_dict(
        dict(
            venue=venue,
            symbol=symbol,
            base=base,
            quote=currency,
            rate=rate.value,
            intervalMs=rate.interval_ms,
            timestamp=int(stamp),
            predicted=predicted,
            **{k: int(v) if k == "nextFundingTime" else float(v) for k, v in extras.items() if v not in (None, "")},
        )
    )


def _ms(iso: str) -> int:
    return round(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


class Adapter:
    def __init__(self, venue: str, request: Requester | None = None, clock: Callable[[], int] | None = None):
        self.venue = venue
        self.request = request or _transport(venue)
        self.clock = clock or (lambda: time.time_ns() // 1_000_000)

    def history(self, symbol: str, start: int, end: int) -> list[FundingRate]:
        if start >= end:
            return []
        v, get = self.venue, self.request
        rows: dict[int, FundingRate] = {}
        if v == "hyperliquid":
            cursor = start
            while cursor < end:
                stop = min(end, cursor + 48 * HOUR)
                page = get(
                    "/info", {"type": "fundingHistory", "coin": symbol, "startTime": cursor, "endTime": stop - 1}
                )
                for x in page:
                    t = x["time"]
                    if start <= t < end:
                        rows[t] = _row(v, symbol, x["fundingRate"], HOUR, t, False, premium=x.get("premium"))
                cursor = stop
        else:
            items: dict[int, dict[str, Any]] = {}
            cursor = end - 1
            while True:
                if v == "binance":
                    page = get(
                        (COIN if symbol.endswith("_PERP") else LINEAR) + "fundingRate",
                        symbol=symbol,
                        endTime=cursor,
                        limit=100,
                    )
                elif v == "bybit":
                    page = get(
                        "/v5/market/funding/history",
                        category=_category(symbol),
                        symbol=symbol,
                        endTime=cursor,
                        limit=200,
                    )["result"]["list"]
                elif v == "okx":
                    page = get("/api/v5/public/funding-rate-history", instId=symbol, after=cursor + 1, limit=100)[
                        "data"
                    ]
                else:
                    iso = datetime.fromtimestamp(cursor / 1000, timezone.utc).isoformat(timespec="milliseconds")
                    page = get("/v4/historicalFunding/" + quote(symbol, safe=""), effectiveBeforeOrAt=iso, limit=100)[
                        "historicalFunding"
                    ]
                if not page:
                    break
                oldest = cursor + 1
                for x in page:
                    t = (
                        _ms(x["effectiveAt"])
                        if v == "dydx"
                        else int(x["fundingRateTimestamp" if v == "bybit" else "fundingTime"])
                    )
                    oldest = min(oldest, t)
                    items[t] = x
                if oldest < start:
                    break
                if oldest > cursor:
                    raise ValueError("funding history cursor stalled")
                cursor = oldest - 1
            previous = None
            for t, x in sorted(items.items()):
                if start <= t < end:
                    if v == "dydx":
                        rows[t] = _row(v, symbol, x["rate"], HOUR, t, False, indexPrice=x["price"])
                    else:
                        if previous is None:
                            raise ValueError(f"missing settlement before {t} for interval inference")
                        interval = round((t - previous) / 60000) * 60000
                        rows[t] = _row(
                            v,
                            symbol,
                            x["realizedRate" if v == "okx" else "fundingRate"],
                            interval,
                            t,
                            False,
                            markPrice=x.get("markPrice"),
                        )
                previous = t
        return [rows[t] for t in sorted(rows)]

    def current_rates(self, symbol: str | None = None) -> list[FundingRate]:
        v, get = self.venue, self.request
        if v == "hyperliquid":
            names = (
                [symbol.split(":")[0] if ":" in symbol else ""]
                if symbol
                else [d["name"] if d else "" for d in get("/info", {"type": "perpDexs"})]
            )
            rows: list[FundingRate] = []
            for name in names:
                body = {"type": "metaAndAssetCtxs"}
                if name:
                    body["dex"] = name
                meta, contexts = get("/info", body)
                rows.extend(
                    self._current(m["name"], x)
                    for m, x in zip(meta["universe"], contexts, strict=True)
                    if not m.get("isDelisted") and (not symbol or symbol == m["name"])
                )
            return rows
        if v == "dydx":
            markets = get("/v4/perpetualMarkets", **({"ticker": symbol} if symbol else {}))["markets"]
            return [self._current(s, x) for s, x in markets.items() if x["status"] == "ACTIVE"]
        if v == "okx":
            symbols = (
                [symbol]
                if symbol
                else [
                    m["instId"]
                    for m in get("/api/v5/public/instruments", instType="SWAP")["data"]
                    if m["state"] == "live"
                ]
            )
            return [self._current(s, x) for s in symbols for x in get("/api/v5/public/funding-rate", instId=s)["data"]]
        params = {"symbol": symbol} if symbol else {}
        if v == "bybit":
            result: list[FundingRate] = []
            for cat in [_category(symbol)] if symbol else ["linear", "inverse"]:
                tickers = get("/v5/market/tickers", category=cat, **params)["result"]["list"]
                result.extend(self._current(x["symbol"], x) for x in tickers if x.get("fundingRate"))
            return result
        records: list[FundingRate] = []
        for prefix in [COIN if symbol.endswith("_PERP") else LINEAR] if symbol else [LINEAR, COIN]:
            active = (
                None
                if symbol
                else {
                    m["symbol"]
                    for m in get(prefix + "exchangeInfo")["symbols"]
                    if m["contractType"] == "PERPETUAL" and m.get("contractStatus", m.get("status")) == "TRADING"
                }
            )
            prices = get(prefix + "premiumIndex", **params)
            limits = {x["symbol"]: int(x["fundingIntervalHours"]) * HOUR for x in get(prefix + "fundingInfo")}
            tickers: list[dict[str, Any]] = cast(list[dict[str, Any]], prices) if isinstance(prices, list) else [prices]
            records.extend(
                self._current(x["symbol"], x, limits.get(x["symbol"], 8 * HOUR))
                for x in tickers
                if int(x["nextFundingTime"]) > 0 and (active is None or x["symbol"] in active)
            )
        return records

    currentRates = current_rates

    def _current(self, s: str, x: dict[str, Any], interval: int = HOUR) -> FundingRate:
        v = self.venue
        if v == "hyperliquid":
            return _row(
                v,
                s,
                x["funding"],
                HOUR,
                self.clock(),
                True,
                markPrice=x["markPx"],
                indexPrice=x["oraclePx"],
                premium=x.get("premium"),
            )
        if v == "dydx":
            return _row(v, s, x["nextFundingRate"], HOUR, self.clock(), True, indexPrice=x["oraclePrice"])
        if v == "okx":
            return _row(
                v,
                s,
                x["fundingRate"],
                int(x["fundingTime"]) - int(x["prevFundingTime"]),
                x["ts"],
                True,
                nextFundingTime=x["fundingTime"],
                premium=x.get("premium"),
            )
        if v == "bybit":
            return _row(
                v,
                s,
                x["fundingRate"],
                int(x["fundingIntervalHour"]) * HOUR,
                x.get("ts") or self.clock(),
                True,
                nextFundingTime=x["nextFundingTime"],
                markPrice=x["markPrice"],
                indexPrice=x["indexPrice"],
            )
        return _row(
            v,
            s,
            x["lastFundingRate"],
            interval,
            x["time"],
            True,
            nextFundingTime=x["nextFundingTime"],
            markPrice=x["markPrice"],
            indexPrice=x["indexPrice"],
        )

    async def stream(self, symbol: str) -> AsyncIterator[FundingRate]:
        from websockets.asyncio.client import connect
        from websockets.exceptions import ConnectionClosed, InvalidHandshake

        urls, sub = _subscription(self.venue, symbol)
        attempt = 0
        while True:
            try:
                async with connect(urls[attempt % len(urls)], max_size=8_000_000) as ws:
                    if sub:
                        await ws.send(json.dumps(sub))
                    interval = HOUR
                    if self.venue == "binance":
                        (snapshot,) = await asyncio.to_thread(self.current_rates, symbol)
                        interval = snapshot.interval_ms
                    state: dict[str, Any] = {}
                    async for message in ws:
                        record = self._frame(symbol, json.loads(message), interval, state)
                        if record is not None:
                            attempt = 0
                            yield record
            except (OSError, ConnectionClosed, InvalidHandshake):
                pass
            await asyncio.sleep(min(30, 2 ** min(attempt, 5)))
            attempt += 1

    def _frame(self, s: str, msg: dict[str, Any], interval: int, state: dict[str, Any]) -> FundingRate | None:
        v = self.venue
        if msg.get("success") is False or msg.get("event") == "error" or msg.get("type") == "error":
            raise ValueError(f"{v} subscription rejected: {msg}")
        if v == "hyperliquid" and msg.get("channel") == "activeAssetCtx":
            return self._current(s, msg["data"]["ctx"])
        if v == "binance" and msg.get("e") == "markPriceUpdate":
            return _row(
                v,
                s,
                msg["r"],
                interval,
                msg["E"],
                True,
                nextFundingTime=msg["T"],
                markPrice=msg["p"],
                indexPrice=msg["i"],
            )
        if v == "okx" and "data" in msg:
            return self._current(s, msg["data"][0])
        if v == "bybit" and "data" in msg:
            state.update(msg["data"])
            return _row(
                v,
                s,
                state["fundingRate"],
                int(state["fundingIntervalHour"]) * HOUR,
                msg["ts"],
                True,
                nextFundingTime=state["nextFundingTime"],
                markPrice=state["markPrice"],
                indexPrice=state["indexPrice"],
            )
        if v == "dydx" and "contents" in msg:
            content = msg["contents"]
            update = content.get("markets", content.get("trading", {})).get(s)
            oracle = content.get("oraclePrices", {}).get(s)
            if update or oracle:
                state.update(update or {})
                state.update(oracle or {})
                if "nextFundingRate" in state and "oraclePrice" in state:
                    return self._current(s, state)


def _category(symbol: str) -> str:
    return "inverse" if symbol.endswith("USD") else "linear"


def _subscription(v: str, symbol: str) -> tuple[list[str], dict[str, Any] | None]:
    if v == "hyperliquid":
        return ["wss://api.hyperliquid.xyz/ws"], {
            "method": "subscribe",
            "subscription": {"type": "activeAssetCtx", "coin": symbol},
        }
    if v == "binance":
        base = "wss://dstream.binance.com/ws/" if symbol.endswith("_PERP") else "wss://fstream.binance.com/market/ws/"
        return [base + symbol.lower() + "@markPrice@1s"], None
    if v == "okx":
        return ["wss://ws.okx.com:8443/ws/v5/public"], {
            "op": "subscribe",
            "args": [{"channel": "funding-rate", "instId": symbol}],
        }
    if v == "bybit":
        return [f"wss://stream.{host}/v5/public/{_category(symbol)}" for host in ("bybit.com", "bytick.com")], {
            "op": "subscribe",
            "args": ["tickers." + symbol],
        }
    return ["wss://indexer.dydx.trade/v4/ws"], {"type": "subscribe", "channel": "v4_markets"}


def adapter(venue: str, *, request: Requester | None = None, clock: Callable[[], int] | None = None) -> Adapter:
    if venue not in HOSTS:
        raise ValueError(f"unknown venue {venue}")
    return Adapter(venue, request, clock)


hyperliquid, binance, bybit, okx, dydx = (adapter(v) for v in HOSTS)
