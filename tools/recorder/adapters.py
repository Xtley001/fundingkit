"""Public mainnet funding observations. Each yielded batch can commit independently."""
import itertools
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote

HOUR = 3_600_000
DAY = 24 * HOUR


@dataclass(frozen=True)
class Issue:
    symbol: str
    message: str


def guarded(symbol, batches):
    try:
        yield from batches
    except Exception as exc:  # noqa: BLE001 - reported per symbol/venue, never fatal
        yield Issue(symbol, repr(exc))


def now():
    return time.time_ns() // 1_000_000


def iso(ts):
    return datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat(timespec="milliseconds")


def millis(s):
    return round(datetime.fromisoformat(s).timestamp() * 1000)


def row(venue, symbol, base, quote_currency, rate, interval, ts, predicted, **extra):
    if not all((symbol, base, quote_currency)) or interval <= 0:
        raise ValueError(f"invalid instrument or interval for {symbol}")
    result = {"venue": venue, "symbol": symbol, "base": base, "quote": quote_currency, "rate": float(rate),
                  "intervalMs": interval, "timestamp": ts, "predicted": predicted}
    for k, v in extra.items():
        if v is not None and v != "":
            result[k] = int(v) if k == "nextFundingTime" else float(v)
    return result


def history_pages(fetch, timestamp, since, end):
    """Read backward to the checkpoint plus one predecessor for interval inference."""
    items = {}
    while True:
        page = fetch(end)
        if not page:
            break
        for item in page:
            items[timestamp(item)] = item
        oldest = min(map(timestamp, page))
        if oldest < since:
            break
        if oldest > end:
            raise ValueError("history cursor failed to move backward")
        end = oldest - 1
    return sorted(items.items())


def intervals(items, since):
    for (previous, _), (ts, item) in itertools.pairwise(items):
        if ts >= since:
            # Settlement stamps can include a few milliseconds of matching-engine delay.
            duration = round((ts - previous) / 60000) * 60000
            if duration <= 0:
                raise ValueError("invalid settlement spacing")
            yield ts, item, duration


def hyperliquid(client, last):
    def info(kind, **fields):
        return client("/info", {"type": kind, **fields})
    dexes = info("perpDexs")
    history = []
    for dex in dexes:
        name = dex["name"] if dex else ""
        meta, contexts = info("metaAndAssetCtxs", dex=name)
        ts = now()
        forecasts = []
        for asset, ctx in zip(meta["universe"], contexts, strict=True):
            if asset.get("isDelisted"):
                continue
            sym = asset["name"]
            base = sym.split(":")[-1]
            forecasts.append(row("hyperliquid", sym, base, "USD", ctx["funding"], HOUR, ts, True,
                                 nextFundingTime=(ts // HOUR + 1) * HOUR, markPrice=ctx["markPx"],
                                 indexPrice=ctx["oraclePx"], premium=ctx["premium"],
                                 openInterestUsd=float(ctx["openInterest"]) * float(ctx["markPx"])))
            history.append((sym, base, ts))
        yield forecasts
    for sym, base, end in history:
        yield from guarded(sym, hyperliquid_history(info, sym, base, end, last(sym)))


def hyperliquid_history(info, sym, base, end, checkpoint):
    cursor = (checkpoint or end - DAY) + 1
    while cursor <= end:
        # A bounded time slice also handles venues which cap rows per response.
        stop = min(end, cursor + 48 * HOUR)
        page = info("fundingHistory", coin=sym, startTime=cursor, endTime=stop)
        yield [row("hyperliquid", sym, base, "USD", x["fundingRate"], HOUR, x["time"], False,
                   premium=x["premium"]) for x in page]
        cursor = stop + 1


def dydx(client, last):
    markets = client("/v4/perpetualMarkets")["markets"]
    ts = now()
    forecasts = []
    active = []
    for sym, m in markets.items():
        if m["status"] != "ACTIVE":
            continue
        base, currency = sym.rsplit("-", 1)
        forecasts.append(row("dydx", sym, base, currency, m["nextFundingRate"], HOUR, ts, True,
                             indexPrice=m["oraclePrice"], nextFundingTime=(ts // HOUR + 1) * HOUR,
                             openInterestUsd=float(m["openInterest"]) * float(m["oraclePrice"])))
        active.append((sym, base, currency))
    yield forecasts
    for sym, base, currency in active:
        yield from guarded(sym, dydx_history(client, sym, base, currency, ts, last(sym)))


def dydx_history(client, sym, base, currency, ts, checkpoint):
    since = (checkpoint or ts - DAY) + 1
    path = "/v4/historicalFunding/" + quote(sym, safe="")
    items = history_pages(lambda end: client(path, limit=100, effectiveBeforeOrAt=iso(end))["historicalFunding"],
                          lambda x: millis(x["effectiveAt"]), since, ts)
    yield [row("dydx", sym, base, currency, x["rate"], HOUR, t, False, indexPrice=x["price"])
           for t, x in items if t >= since]




def bybit(client, last):
    for category in ("linear", "inverse"):
        yield from guarded(category, bybit_category(client, last, category))


def bybit_category(client, last, category):
    def fetch(path, **params):
        return client("/v5/market/" + path, category=category, **params)
    instruments = {}
    cursor = ""
    while True:
        page = fetch("instruments-info", limit=500, cursor=cursor)["result"]
        for x in page["list"]:
            if x["contractType"].endswith("Perpetual") and x["status"] == "Trading":
                instruments[x["symbol"]] = x
        next_cursor = page["nextPageCursor"]
        if not next_cursor:
            break
        if next_cursor == cursor:
            raise ValueError("instrument pagination stalled")
        cursor = next_cursor
    tickers = fetch("tickers")
    ts = int(tickers["time"])
    for t in tickers["result"]["list"]:
        sym = t["symbol"]
        if sym in instruments:
            yield from guarded(sym, bybit_symbol(fetch, last(sym), ts, t, instruments[sym], category))


def bybit_symbol(fetch, checkpoint, ts, t, inst, category):
    sym = t["symbol"]
    base, currency = inst["baseCoin"], inst["quoteCoin"]
    interval = int(t.get("fundingIntervalHour") or 0)*HOUR or int(inst["fundingInterval"])*60000
    fields = {"nextFundingTime": t["nextFundingTime"], "cap": inst["upperFundingRate"],
                  "floor": inst["lowerFundingRate"], "markPrice": t["markPrice"], "indexPrice": t["indexPrice"],
                  "openInterestUsd": t["openInterest"] if category == "inverse" else t["openInterestValue"]}
    if category == "linear":
        try:
            premium = fetch("premium-index-price-kline", symbol=sym, interval=1,
                            end=ts//60000*60000-1, limit=1)["result"]["list"]
            if premium:
                fields["premium"] = premium[0][4]
        except (ValueError, OSError) as exc:
            yield Issue(sym, f"premium: {exc}")
    yield [row("bybit", sym, base, currency, t["fundingRate"], interval, ts, True, **fields)]
    since = (checkpoint or ts - DAY) + 1
    items = history_pages(lambda end: fetch("funding/history", symbol=sym, endTime=end, limit=200)["result"]["list"],
                          lambda x: int(x["fundingRateTimestamp"]), since, ts)
    yield [row("bybit", sym, base, currency, x["fundingRate"], duration, stamp, False)
           for stamp, x, duration in intervals(items, since)]


def okx(client, last):
    def get(path, **params):
        return client("/api/v5/" + path, **params)["data"]
    markets = get("public/instruments", instType="SWAP")
    marks = {x["instId"]: x for x in get("public/mark-price", instType="SWAP")}
    oi = {x["instId"]: x for x in get("public/open-interest", instType="SWAP")}
    for m in markets:
        if m["state"] == "live":
            sym = m["instId"]
            yield from guarded(sym, okx_symbol(get, m, last(sym), marks, oi))


def okx_symbol(get, m, checkpoint, marks, oi):
    sym = m["instId"]
    base, currency = m["uly"].rsplit("-", 1)
    f, = get("public/funding-rate", instId=sym)
    ts, target = int(f["ts"]), int(f["fundingTime"])
    since = (checkpoint or ts - DAY) + 1
    items = history_pages(lambda end: get("public/funding-rate-history", instId=sym, after=end+1, limit=100),
                          lambda x: int(x["fundingTime"]), since, ts)
    yield [row("okx", sym, base, currency, x["realizedRate"], duration, t, False)
           for t, x, duration in intervals(items, since)]
    previous = int(f.get("prevFundingTime") or (items[-1][0] if items else 0))
    if not previous:
        raise ValueError("unknown previous settlement")
    index, = get("market/index-tickers", instId=m["uly"])
    observed = max(ts, int(index["ts"]), int(marks[sym]["ts"]), int(oi[sym]["ts"]))
    if observed >= target:
        raise ValueError("snapshot crossed its settlement")
    yield [row("okx", sym, base, currency, f["fundingRate"], target-previous, observed, True, nextFundingTime=target,
               cap=f["maxFundingRate"], floor=f["minFundingRate"], interestRate=f["interestRate"],
               premium=f["premium"], markPrice=marks[sym]["markPx"], indexPrice=index["idxPx"],
               openInterestUsd=oi[sym]["oiUsd"])]


def binance(client, last):
    for coin_margined in (False, True):
        yield from guarded("COIN-M" if coin_margined else "USD-M", binance_market(client, last, coin_margined))


def binance_market(client, last, coin_margined):
    endpoint = "https://dapi.binance.com/dapi/v1/" if coin_margined else "/fapi/v1/"
    def get(path, **params):
        return client(endpoint + path, **params)
    markets = get("exchangeInfo")["symbols"]
    prices = {x["symbol"]: x for x in get("premiumIndex")}
    limits = {x["symbol"]: x for x in get("fundingInfo")}
    for m in markets:
        if m["contractType"] == "PERPETUAL" and m.get("contractStatus", m.get("status")) == "TRADING":
            sym = m["symbol"]
            yield from guarded(sym, binance_symbol(get, m, prices, limits, last(sym), coin_margined))


def binance_symbol(get, m, prices, limits, checkpoint, coin_margined):
    sym = m["symbol"]
    p = prices[sym]
    base, currency = m["baseAsset"], m["quoteAsset"]
    ts = int(p["time"])
    since = (checkpoint or ts - DAY) + 1
    items = history_pages(lambda end: get("fundingRate", symbol=sym, endTime=end, limit=100),
                          lambda x: int(x["fundingTime"]), since, ts)
    yield [row("binance", sym, base, currency, x["fundingRate"], duration, t, False, markPrice=x.get("markPrice"))
           for t, x, duration in intervals(items, since)]
    info = limits.get(sym, {})
    target = int(p["nextFundingTime"])
    if items:
        interval = round((target - items[-1][0]) / 60000) * 60000
    elif info.get("fundingIntervalHours"):
        interval = int(info["fundingIntervalHours"]) * HOUR
    else:
        raise ValueError("unknown settlement interval")
    oi = get("openInterest", symbol=sym)
    premium = get("premiumIndexKlines", symbol=sym, interval="1m", limit=1, endTime=ts//60000*60000-1)
    observed = max(ts, int(oi["time"]))
    if observed >= target:
        raise ValueError("snapshot crossed its settlement")
    oi_unit_usd = float(m["contractSize"]) if coin_margined else float(p["markPrice"])
    yield [row("binance", sym, base, currency, p["lastFundingRate"], interval, observed, True,
               premium=premium[-1][4], nextFundingTime=target, markPrice=p["markPrice"],
               indexPrice=p["indexPrice"], interestRate=p["interestRate"],
               cap=info.get("adjustedFundingRateCap"), floor=info.get("adjustedFundingRateFloor"),
               openInterestUsd=float(oi["openInterest"]) * oi_unit_usd)]


ADAPTERS = {f.__name__: f for f in (hyperliquid, dydx, binance, bybit, okx)}
