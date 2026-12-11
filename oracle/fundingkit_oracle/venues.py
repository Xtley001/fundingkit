"""Exact funding arithmetic. Premium samples are ordered equal-duration observations."""
from fractions import Fraction as F


def average(samples, weighted):
    weights = range(1, len(samples) + 1) if weighted else [1] * len(samples)
    return sum(F(str(value)) * weight for value, weight in zip(samples, weights)) / sum(weights)


def settle(venue, premium, interest, interval_ms, floor, cap, multiplier=1, damper="0.0005"):
    p, i, lo, hi, m = (F(str(x)) for x in (premium, interest, floor, cap, multiplier))
    ratio = F(interval_ms, 28_800_000)
    if venue == "dydx":
        result = p * ratio + i
    else:
        delta = F(str(damper))
        # Equivalent to moving premium toward interest by at most delta.
        adjusted = sorted((p - delta, i, p + delta))[1]
        result = adjusted * ratio * m
    return min(hi, max(lo, result))


def recorded(case):
    samples = list(map(F, case["samples"]))
    venue = case["venue"]
    if not case["predict"]:
        premium = samples[0]
    elif venue == "dydx":
        premium = F(int(sum(v*10**6 for v in samples)/len(samples)), 10**6)
    else:
        premium = average(samples, venue in ("bybit", "okx") or (venue == "binance" and case["interval"] != 3600000))
    return settle(venue, premium, case["interest"], case["interval"], case["floor"], case["cap"],case["multiplier"], case.get("damper","0.0005"))
