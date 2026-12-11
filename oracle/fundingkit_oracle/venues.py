"""Exact funding arithmetic. Premium samples are ordered equal-duration observations."""
from fractions import Fraction as F


def average(samples, weighted):
    weights = range(1, len(samples) + 1) if weighted else [1] * len(samples)
    return sum(F(str(value)) * weight for value, weight in zip(samples, weights)) / sum(weights)


def settle(venue, premium, interest, interval_ms, floor, cap, multiplier=1):
    p, i, lo, hi, m = (F(str(x)) for x in (premium, interest, floor, cap, multiplier))
    ratio = F(interval_ms, 28_800_000)
    if venue == "dydx":
        result = p * ratio + i
    else:
        delta = F(1, 2000)
        # Equivalent to moving premium toward interest by at most delta.
        adjusted = sorted((p - delta, i, p + delta))[1]
        result = adjusted * ratio * m
    return min(hi, max(lo, result))
