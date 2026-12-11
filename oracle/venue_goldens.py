"""Derive settlement test inputs from immutable venue responses, retaining their realized outputs."""
import json
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction
from pathlib import Path

from fundingkit_oracle.venues import settle

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "fixtures/raw"
GOLDEN = ROOT / "fixtures/golden/venues"
HOUR = 3600000


def read(venue, name):
    return json.loads((RAW / venue / "2026-12-11" / (name + ".json")).read_bytes())


def case(venue, settlement, samples, interval, interest, floor, cap, expected, tolerance, predict=False):
    return {"venue": venue, "settlement": settlement, "samples": list(map(str, samples)), "interval": interval,
                "now": interval, "interest": str(interest), "floor": str(floor), "cap": str(cap), "multiplier": "1",
                "predict": predict, "expected": str(expected), "tolerance": str(tolerance)}


def hyperliquid():
    cases = [case("hyperliquid", x["time"], [x["premium"]], HOUR, ".0001", "-.005", ".005",
                 x["fundingRate"], "1e-10") for x in read("hyperliquid", "funding")]

    cfg = read("hyperliquid", "dexes")
    for symbol in ("xyz:SP500","para:10Y"):
        dex = next(d for d in cfg if d and d["name"] == symbol.split(":")[0])
        multiplier = dict(dex["assetToFundingMultiplier"])[symbol]
        damper = dict(dex["assetToFundingClamp"]).get(symbol, ".0003")
        interest = dict(dex["assetToFundingInterestRate"]).get(symbol,".0001")
        for x in read("hyperliquid", symbol.replace(":","-")):
            entry = case("hyperliquid",x["time"],[x["premium"]],HOUR,interest,"-.005",".005",x["fundingRate"],"1e-10")
            cases.append(dict(entry, multiplier=multiplier, damper=damper, symbol=symbol))
    return cases


def envelope(venue, settlement, bounds, interval, interest, floor, cap, recorded, label):
    """Two settle cases (weighted low and high premium) when both give the recorded rate.

    The formula is monotone in the premium, so equal outputs at both envelopes prove
    the settlement exactly. Returns [] when the envelope is too wide to decide. A
    decided envelope that disagrees with the venue's recorded rate is a formula
    error and stops the build.
    """
    lo, hi = (settle(venue, p, interest, interval, floor, cap) for p in bounds)
    if lo != hi:
        return []
    assert lo == Fraction(str(recorded)), f"{label}: formula gives {lo}, venue recorded {recorded}"
    return [case(venue, settlement, [p], interval, interest, floor, cap, recorded, "1e-18") for p in bounds]


def binance_intervals():
    """Envelope-proven settlements for every recorded symbol (1h, 4h and 8h intervals)."""
    info = {r["symbol"]: r for r in read("binance", "fundingInfo")}
    cases, undecided = [], []
    for path in sorted((RAW / "binance/2026-12-11").glob("*-premium.json")):
        symbol = path.name[:-len("-premium.json")]
        if symbol == "BNBUSDT":
            continue  # covered by binance() below
        settled = read("binance", symbol + "-funding")
        end = settled[-1]["fundingTime"] // 60000 * 60000
        start = settled[-2]["fundingTime"] // 60000 * 60000
        interval = end - start
        candles = read("binance", symbol + "-premium")
        if interval not in (HOUR, 4 * HOUR, 8 * HOUR) or [r[0] for r in candles] != list(range(start, end, 60000)) \
                or any(r[8] != 12 for r in candles):
            undecided.append(symbol)
            continue
        # Hourly symbols weight samples equally; longer intervals weight the
        # k-th five-second sample by k.
        weights = [12] * len(candles) if interval == HOUR else \
            [sum(range(i * 12 + 1, i * 12 + 13)) for i in range(len(candles))]
        bounds = [sum(w * D(r[j]) for w, r in zip(weights, candles)) / sum(weights) for j in (3, 2)]
        limits = info.get(symbol, {"adjustedFundingRateFloor": "-0.02", "adjustedFundingRateCap": "0.02"})
        found = envelope("binance", settled[-1]["fundingTime"], bounds, interval,
                         read("binance", symbol + "-terms")["interestRate"], limits["adjustedFundingRateFloor"],
                         limits["adjustedFundingRateCap"], settled[-1]["fundingRate"], symbol)
        (cases.extend(found) if found else undecided.append(symbol))
    print(f"binance: {len(cases) // 2} settlements proven, undecided: {', '.join(undecided) or 'none'}")
    return cases


def bybit_intervals():
    """Envelope-proven settlements for recorded 1h and 4h Bybit symbols.

    Bybit's help page writes the scaling as x (8/N); these cases show the venue
    applies N/8 like Binance and OKX (a 4h symbol on the plateau settles at
    interest x 4/8).
    """
    listing = {r["symbol"]: r for r in read("bybit", "instruments")["result"]["list"]}
    cases, undecided = [], []
    for path in sorted((RAW / "bybit/2026-12-11").glob("*USDT-premium.json")):
        symbol = path.name[:-len("-premium.json")]
        terms = listing[symbol]
        interval = int(terms["fundingInterval"]) * 60000
        settled = read("bybit", symbol + "-funding")["result"]["list"][0]
        end = int(settled["fundingRateTimestamp"])
        candles = read("bybit", symbol + "-premium")["result"]["list"][::-1]
        if [int(r[0]) for r in candles] != list(range(end - interval, end, 60000)):
            undecided.append(symbol)
            continue
        weights = range(1, len(candles) + 1)
        bounds = [sum(w * D(r[j]) for w, r in zip(weights, candles)) / sum(weights) for j in (3, 2)]
        found = envelope("bybit", end, bounds, interval, ".0001", terms["lowerFundingRate"],
                         terms["upperFundingRate"], settled["fundingRate"], symbol)
        (cases.extend(found) if found else undecided.append(symbol))
    print(f"bybit: {len(cases) // 2} settlements proven, undecided: {', '.join(undecided) or 'none'}")
    return cases


def binance():
    settled = read("binance", "BNBUSDT-funding")
    end = settled[-1]["fundingTime"]
    start = settled[-2]["fundingTime"] // 60000 * 60000
    candles = read("binance", "BNBUSDT-premium")
    stamps = list(range(start, end, 60000))
    assert [r[0] for r in candles] == stamps and all(r[8] == 12 for r in candles)
    # All twelve 5-second samples lie between the recorded minute extrema.
    # Sum their exact chronological weights for each minute.
    weights = [sum(range(i*12+1, i*12+13)) for i in range(len(candles))]
    interest = read("binance", "BNBUSDT-terms")["interestRate"]
    bounds = [sum(w*D(r[j]) for w,r in zip(weights,candles))/sum(weights) for j in (3,2)]
    assert all(abs(p-D(interest)) <= D(".0005") for p in bounds)
    # Test the interest plateau independent of symbol caps, using the venue-wide outer limits.
    return [case("binance", end, [p], end-start, interest, "-1", "1", settled[-1]["fundingRate"], "0")
            for p in bounds]


def bybit():
    end = 1796140800000
    history = read("bybit", "btc-history")["result"]["list"]
    settled = next(x for x in history if int(x["fundingRateTimestamp"]) == end)
    terms, = read("bybit", "terms")["result"]["list"]
    duration = int(terms["fundingInterval"])*60000
    candles = read("bybit", f"flat-{end}")["result"]["list"][::-1]
    assert [int(x[0]) for x in candles] == list(range(end-duration,end,60000))
    # The weighted lower and upper envelopes land on the same interest plateau.
    return [case("bybit",end,[r[j] for r in candles],duration,".0001",terms["lowerFundingRate"],
                 terms["upperFundingRate"],settled["fundingRate"],"1e-18",True) for j in (3,2)]


def dydx():
    settled, = read("dydx", "funding")["historicalFunding"]
    params = read("dydx", "market")["perpetual"]["params"]
    tier = next(x for x in read("dydx","liquidity_tiers")["liquidity_tiers"] if x["id"] == params["liquidity_tier"])
    factor = D(read("dydx","params")["params"]["funding_rate_clamp_factor_ppm"]) / 10**6
    cap = factor * D(tier["initial_margin_ppm"])/10**6 * (1-D(tier["maintenance_fraction_ppm"])/10**6) / 8
    state = read("dydx", "samples")["premium_samples"]
    ppm = next(x["premiums"] for x in state["all_market_premiums"] if x["perpetual_id"] == params["id"])
    assert len(ppm) == state["num_premiums"] == 60
    for label in ("params","liquidity_tiers","market","samples"):
        assert int(read("dydx",label+".source")["headers"]["x-cosmos-block-height"]) == int(settled["effectiveAtHeight"])-1
    return [case("dydx", settled["effectiveAt"], [D(x)/10**6 for x in ppm], HOUR,
                 D(params["default_funding_ppm"])/8000000, -cap, cap, settled["rate"], "1e-18", True)]


def okx():
    settled, prev = read("okx","funding")["data"]
    end, start = int(settled["fundingTime"]), int(prev["fundingTime"])
    raw = sorted((int(x["ts"]), x["premium"]) for p in (RAW/"okx/2026-12-11").glob("premium[0-9].json")
                 for x in json.loads(p.read_bytes())["data"] if start <= int(x["ts"]) < end)
    assert [ts//60000 for ts,_ in raw] == list(range(start//60000, end//60000))
    terms, = read("okx","terms")["data"]
    return [case("okx",end,[x for _,x in raw],end-start,terms["interestRate"],terms["minFundingRate"],
                 terms["maxFundingRate"],settled["realizedRate"],"1e-15",True)]


BUILDERS = {"hyperliquid": [hyperliquid], "binance": [binance, binance_intervals],
            "bybit": [bybit, bybit_intervals], "dydx": [dydx], "okx": [okx]}


def build(venue):
    """All golden cases for one venue, in file order."""
    with localcontext() as ctx:
        ctx.prec = 60
        return [c for make in BUILDERS[venue] for c in make()]


if __name__ == "__main__":
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for venue in BUILDERS:
        (GOLDEN/(venue+".json")).write_text(json.dumps(build(venue),indent=2)+"\n")
