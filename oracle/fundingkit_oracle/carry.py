"""Reference oracle for ``fundingkit.carry`` curve functions (L6).

Independent of the Rust code: it works from the growth factor ``G`` over the
tenor (``F/S`` for a future, ``1 + r t`` / ``(1 + r)^t`` / ``e^(r t)`` for a
quoted rate) in 80-digit ``Decimal``, with ``t`` = tenor / 365 days (ACT/365).
Output shape is the same as ``core_math``: ``{field: (exact, scale)}``.
"""

from __future__ import annotations

import math
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

from . import OracleError

YEAR_MS = 365 * 86_400_000
MAX = Decimal(sys.float_info.max)
SOURCES = ["funding", "basis", "lending", "borrow", "staking"]
BASES = ("simple", "compound", "continuous")


def _f(what: str, v: Any) -> Decimal:
    if v is None or isinstance(v, bool) or not math.isfinite(float(v)):
        raise OracleError("invalid_argument", f"{what} must be finite")
    return Decimal(float(v))


def _basis(c: Any) -> str:
    if c not in BASES:
        raise OracleError("invalid_argument", f"unknown compounding {c!r}")
    return c


def _years(tenor: Any) -> Decimal:
    if not isinstance(tenor, int) or isinstance(tenor, bool) or tenor <= 0:
        raise OracleError("invalid_argument", "tenor must be a positive integer of ms")
    return Decimal(tenor) / Decimal(YEAR_MS)


def _log_growth(rate: Decimal, basis: str, t: Decimal) -> Decimal:
    if basis == "continuous":
        return rate * t
    growth = 1 + rate * t if basis == "simple" else 1 + rate
    if growth <= 0:
        raise OracleError("invalid_argument", "loses 100% or more over the tenor")
    return growth.ln() * (t if basis == "compound" else 1)


def _annual(log_g: Decimal, basis: str, t: Decimal) -> Decimal:
    per_year = log_g / t
    if basis == "continuous":
        out = per_year
    elif basis == "compound":
        if per_year > 710:
            raise OracleError("overflow", "annual rate does not fit in a double")
        out = per_year.exp() - 1
    else:
        if log_g > 710:
            raise OracleError("overflow", "annual rate does not fit in a double")
        out = (log_g.exp() - 1) / t
    if abs(out) > MAX:
        raise OracleError("overflow", "annual rate does not fit in a double")
    return out


def _scale(out: Decimal, log_g: Decimal, t: Decimal) -> Fraction:
    # Float error comes from rounding the growth (relative to 1 + |log G|) and
    # from scaling by 1/t; express it on the size of the output.
    return Fraction(abs(out) + (1 + abs(out)) * (1 + abs(log_g)) * (1 + 1 / t))


def implied_rate(a: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    with localcontext() as c:
        c.prec = 80
        spot, future = _f("spot", a["spot"]), _f("future", a["future"])
        if spot <= 0 or future <= 0:
            raise OracleError("invalid_argument", "prices must be positive")
        t = _years(a["tenorMs"])
        basis = _basis(a["compounding"])
        log_g = (future / spot).ln()
        out = (future / spot - 1) / t if basis == "simple" else _annual(log_g, basis, t)
        return {"rate": (Fraction(out), _scale(out, log_g, t))}


def convert_rate(a: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    with localcontext() as c:
        c.prec = 80
        t = _years(a["tenorMs"])
        r = _f("rate", a["rate"])
        src, dst = _basis(a["from"]), _basis(a["to"])
        if src == dst:
            return {"rate": (Fraction(r), Fraction(0))}
        log_g = _log_growth(r, src, t)
        out = _annual(log_g, dst, t)
        return {"rate": (Fraction(out), _scale(out, log_g, t) + Fraction(abs(r)))}


def _point(source, venue, symbol, tenor, rate, scale, basis, ts, expiry=None) -> dict[str, Any]:
    return {"source": source, "venue": venue, "symbol": symbol, "tenorMs": tenor, "rate": (rate, scale),
            "compounding": basis, "timestamp": ts, "expiry": expiry}


def curve(a: dict[str, Any]) -> dict[str, tuple[Any, Fraction]]:
    basis = _basis(a["compounding"])
    points = []
    with localcontext() as c:
        c.prec = 80
        for row in a.get("funding", []):
            ms = row["intervalMs"]
            r = _f("rate", row["rate"])
            t = _years(ms)
            if basis == "simple":
                out, log_g = r / t, Decimal(0)
            else:
                log_g = _log_growth(r, "compound", Decimal(1))  # one interval: growth 1 + r
                out = _annual(log_g, basis, t)
            points.append(_point("funding", row["venue"], row["symbol"], ms, Fraction(out),
                                 _scale(out, log_g, t), basis, row["timestamp"]))
        for q in a.get("futures", []):
            tenor = q["expiry"] - q["timestamp"]
            if tenor <= 0:
                raise OracleError("invalid_argument", "expired")
            (x, s), = implied_rate({"spot": q["indexPrice"], "future": q["price"], "tenorMs": tenor,
                                    "compounding": basis}).values()
            points.append(_point("basis", q["venue"], q["symbol"], tenor, x, s, basis, q["timestamp"], q["expiry"]))
        for q in a.get("rates", []):
            if q["source"] not in ("lending", "borrow", "staking"):
                raise OracleError("invalid_argument", "rate quotes are lending, borrow or staking")
            (x, s), = convert_rate({"rate": q["rate"], "from": q["compounding"], "to": basis,
                                    "tenorMs": q["tenorMs"]}).values()
            points.append(_point(q["source"], q["venue"], q["asset"], q["tenorMs"], x, s, basis, q["timestamp"]))
    points.sort(key=lambda p: (p["tenorMs"], SOURCES.index(p["source"]), p["venue"], p["symbol"], p["timestamp"]))
    out: dict[str, tuple[Any, Fraction]] = {}
    for i, p in enumerate(points):
        for k, v in p.items():
            if k == "rate":
                out[f"{i}.rate"] = v
            elif k == "expiry" and v is None:
                continue
            else:
                out[f"{i}.{k}"] = (v if isinstance(v, str) else Fraction(v), Fraction(0))
    return out


FUNCTIONS = {
    "carry_implied_rate": implied_rate,
    "carry_convert_rate": convert_rate,
    "carry_curve": curve,
}
