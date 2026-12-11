"""Record the immutable venue responses that oracle/venue_goldens.py turns into goldens.

Each response is saved once under fixtures/raw/<venue>/<date>/<label>.json with a
<label>.source.json sidecar naming the URL and fetch time. Existing files are never
re-fetched, so re-running only fills gaps.

    python tools/recorder/capture_goldens.py [--date 2026-12-11]

Binance and Bybit settlements are checked with the envelope method: every sample
lies between its minute candle's low and high, the formula is monotone in the
premium, so if the weighted low and weighted high envelopes give the same rate,
that rate is exact. Several symbols per funding interval are recorded because
only those whose envelope collapses (interest plateau, or both bounds beyond the
cap) become goldens.
"""
import argparse
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "fixtures" / "raw"
BINANCE = "https://fapi.binance.com/fapi/v1/"
# api.bybit.com is unreachable from some networks; bytick is Bybit's documented alternate host.
BYBIT = "https://api.bytick.com/v5/market/"


HYPERLIQUID = "https://api.hyperliquid.xyz/info"
DYDX_INDEXER = "https://indexer.dydx.trade/v4/"
DYDX_REST = "https://dydx-ops-rest.kingnodes.com/dydxprotocol/perpetuals/"
OKX = "https://www.okx.com/api/v5/public/"
HEIGHT = "x-cosmos-block-height"


def get(venue, day, label, url, body=None, headers=None):
    """Fetch once and keep the raw bytes. `body` makes it a JSON POST; a block-height
    header pins a Cosmos REST read to that height and is checked on the response."""
    folder = ROOT / venue / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (label + ".json")
    if path.exists():
        return json.loads(path.read_bytes())
    headers = headers or {}
    for attempt in range(4):
        try:
            request = urllib.request.Request(
                url, data=json.dumps(body).encode() if body is not None else None,
                headers={"User-Agent": "fundingkit-recorder/0.1", "Content-Type": "application/json", **headers})
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read()
                height = response.headers.get("grpc-metadata-" + HEIGHT, response.headers.get(HEIGHT))
            if HEIGHT in headers and height != headers[HEIGHT]:
                raise ValueError(f"served height {height}, requested {headers[HEIGHT]}")
            obj = json.loads(raw)
            if isinstance(obj, dict) and str(obj.get("code", obj.get("retCode", 0))) not in ("0", "200"):
                raise ValueError(str(obj)[:200])
            path.write_bytes(raw)
            source = {"url": url, "headers": headers, "fetchedAt": datetime.now(timezone.utc).isoformat()}
            if body is not None:
                source["body"] = body
            (folder / (label + ".source.json")).write_text(json.dumps(source, indent=2) + "\n")
            return obj
        except Exception as error:  # noqa: BLE001 - retried, then raised
            print(venue, label, attempt, str(error)[:160], flush=True)
            time.sleep(1 + attempt)
    raise RuntimeError(f"{venue}/{label}")


def hyperliquid(day):
    """Perp dex settings (HIP-3 multipliers, clamps, interest) and a day of settlements."""
    get("hyperliquid", day, "dexes", HYPERLIQUID, {"type": "perpDexs"})
    end = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000) + 1000
    for coin, label in (("xyz:SP500", "xyz-SP500"), ("para:10Y", "para-10Y"), ("para:HYPE2", "hip3")):
        get("hyperliquid", day, label, HYPERLIQUID,
            {"type": "fundingHistory", "coin": coin, "startTime": end - 1000 - 86_400_000, "endTime": end})


def dydx(day):
    """The latest BTC-USD settlement plus chain state read at the block before it."""
    settled = get("dydx", day, "funding", DYDX_INDEXER + "historicalFunding/BTC-USD?limit=1")["historicalFunding"][0]
    pin = {HEIGHT: str(int(settled["effectiveAtHeight"]) - 1)}
    for label, path in (("samples", "premium_samples"), ("market", "perpetual/0"), ("params", "params"),
                        ("liquidity_tiers", "liquidity_tiers")):
        get("dydx", day, label, DYDX_REST + path, headers=pin)


def okx(day):
    """The last two BTC-USDT-SWAP settlements and every minute premium between them."""
    history = get("okx", day, "funding", OKX + "funding-rate-history?instId=BTC-USDT-SWAP&limit=2")["data"]
    get("okx", day, "terms", OKX + "funding-rate?instId=BTC-USDT-SWAP")
    end, start = int(history[0]["fundingTime"]), int(history[1]["fundingTime"])
    for page in range(6):
        rows = get("okx", day, f"premium{page}", OKX + f"premium-history?instId=BTC-USDT-SWAP&limit=100&after={end}")["data"]
        if not rows:
            break
        end = int(rows[-1]["ts"])
        if end <= start:
            break


def binance(day, per_interval, extra=()):
    info = get("binance", day, "fundingInfo", BINANCE + "fundingInfo")
    by_hours = {1: [], 4: []}
    for row in info:
        hours = int(row["fundingIntervalHours"])
        if hours in by_hours and row["symbol"].endswith("USDT"):
            by_hours[hours].append(row["symbol"])
    symbols = ["BTCUSDT", "ETHUSDT"] + by_hours[4][:per_interval] + by_hours[1][:per_interval] + list(extra)
    for symbol in symbols:
        query = "symbol=" + symbol
        try:
            history = get("binance", day, symbol + "-funding", BINANCE + f"fundingRate?{query}&limit=2")
            get("binance", day, symbol + "-terms", BINANCE + "premiumIndex?" + query)
            end = int(history[-1]["fundingTime"]) // 60000 * 60000
            start = int(history[-2]["fundingTime"]) // 60000 * 60000
            get("binance", day, symbol + "-premium", BINANCE +
                f"premiumIndexKlines?{query}&interval=1m&limit=1000&startTime={start}&endTime={end - 1}")
        except RuntimeError as error:  # a flaky host should not drop the remaining symbols
            print("skipped", error)


def bybit(day, per_interval):
    listing = get("bybit", day, "instruments", BYBIT + "instruments-info?category=linear&limit=1000")
    by_minutes = {60: [], 240: []}
    for row in listing["result"]["list"]:
        minutes = int(row["fundingInterval"])
        if minutes in by_minutes and row["symbol"].endswith("USDT") and row["status"] == "Trading":
            by_minutes[minutes].append(row["symbol"])
    for symbol in by_minutes[240][:per_interval] + by_minutes[60][:per_interval]:
        query = "category=linear&symbol=" + symbol
        try:
            history = get("bybit", day, symbol + "-funding", BYBIT + f"funding/history?{query}&limit=2")
            end = int(history["result"]["list"][0]["fundingRateTimestamp"])
            minutes = next(int(r["fundingInterval"]) for r in listing["result"]["list"] if r["symbol"] == symbol)
            get("bybit", day, symbol + "-premium", BYBIT +
                f"premium-index-price-kline?{query}&interval=1&limit=1000&start={end - minutes * 60000}&end={end - 1}")
        except RuntimeError as error:  # a flaky host should not drop the remaining symbols
            print("skipped", error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--per-interval", type=int, default=8)
    parser.add_argument("--binance-symbols", default="", help="extra comma-separated Binance symbols")
    parser.add_argument("--skip-bybit", action="store_true")
    args = parser.parse_args()
    extra = [x for x in args.binance_symbols.split(",") if x]
    captures = [lambda: hyperliquid(args.date), lambda: dydx(args.date), lambda: okx(args.date),
                lambda: binance(args.date, args.per_interval, extra)]
    if not args.skip_bybit:
        captures.append(lambda: bybit(args.date, args.per_interval))
    for capture in captures:
        try:
            capture()
        except Exception as error:  # noqa: BLE001 - report and continue with the next venue
            print("capture failed:", error)
