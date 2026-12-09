"""Reference oracle for fundingkit: slow, obviously correct, exact.

Written straight from the formulas with Python ``Decimal`` / ``Fraction`` and
no reference to the Rust code. Used for differential tests (the fast Rust core
must agree within a stated ulp bound) and to cross-check golden fixtures.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from fractions import Fraction

MAX_INTERVAL_MS = 2**53 - 1
_UNIT_MS = {"ms": 1, "s": 1_000, "m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
_INTERVAL_RE = re.compile(r"([0-9]+)(ms|s|m|h|d|w)")


class OracleError(ValueError):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code


def interval_ms(interval: str | float) -> int:
    """Interval in whole ms, from ``"8h"``-style strings or a whole number of ms."""
    if isinstance(interval, bool):
        raise OracleError("invalid_interval", "bool is not an interval")
    if isinstance(interval, str):
        m = _INTERVAL_RE.fullmatch(interval)
        if not m or not m.group(1).isascii():
            raise OracleError("invalid_interval", f"cannot parse {interval!r}")
        ms = int(m.group(1)) * _UNIT_MS[m.group(2)]
    elif isinstance(interval, int):
        ms = interval
    elif isinstance(interval, float):
        if not math.isfinite(interval) or not interval.is_integer():
            raise OracleError("invalid_interval", f"{interval!r} is not a whole number of ms")
        ms = int(interval)
    else:
        raise OracleError("invalid_interval", f"unsupported type {type(interval).__name__}")
    if not 1 <= ms <= MAX_INTERVAL_MS:
        raise OracleError("invalid_interval", f"{ms} ms outside 1..2^53-1")
    return ms


def to_interval(value: float, source: str | float, target: str | float) -> Fraction:
    """Exact ``value × target / source``, as a Fraction (no rounding at all)."""
    if not math.isfinite(value):
        raise OracleError("non_finite_rate", f"{value!r}")
    s, t = interval_ms(source), interval_ms(target)
    return Fraction(Decimal.from_float(value)) * t / s


def nearest_float(x: Fraction) -> float:
    """``x`` rounded to the nearest double (ties to even), or raise ``overflow``."""
    try:
        f = float(x)  # Fraction.__float__ is correctly rounded
    except OverflowError:
        raise OracleError("overflow", "result does not fit in a double") from None
    if f in (float("inf"), float("-inf")):
        raise OracleError("overflow", "result does not fit in a double")
    return f
