"""Derive settlement test inputs from immutable venue responses, retaining their realized outputs."""
import json
from decimal import Decimal as D, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "fixtures/raw"
GOLDEN = ROOT / "fixtures/golden/venues"
HOUR = 3600000


def read(venue, name):
    return json.loads((RAW / venue / "2026-12-11" / (name + ".json")).read_bytes())


def case(venue, settlement, samples, interval, interest, floor, cap, expected, tolerance, predict=False):
    return dict(venue=venue, settlement=settlement, samples=list(map(str, samples)), interval=interval,
                now=interval, interest=str(interest), floor=str(floor), cap=str(cap), multiplier="1",
                predict=predict, expected=str(expected), tolerance=str(tolerance))


def hyperliquid():
    return [case("hyperliquid", x["time"], [x["premium"]], HOUR, ".0001", "-.005", ".005",
                 x["fundingRate"], "1e-10") for x in read("hyperliquid", "funding")]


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


if __name__ == "__main__":
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for make in (hyperliquid, binance, bybit, dydx, okx):
        with localcontext() as ctx:
            ctx.prec = 60
            (GOLDEN/(make.__name__+".json")).write_text(json.dumps(make(),indent=2)+"\n")
