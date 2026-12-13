"""Reference oracle for the L2 core math: units, annualize, fees, carry.

Written from the formulas in docs/ with exact ``Fraction`` arithmetic (and
80-digit ``Decimal`` for logs and exponentials), not from the Rust code.

Every function takes the shared fixture ``args`` dict and returns
``{field: (exact, scale)}``: the exact answer and the magnitude a float
implementation's error is measured against (``|got - exact| <= tol * scale``).
For sums and differences ``scale`` is the sum of the magnitudes of the terms,
which is the standard error bound of floating-point summation. ``None`` as the
exact value means the function returns null. Errors raise ``OracleError``.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

from . import OracleError, interval_ms

YEAR_MS = 365 * 86_400_000
HOUR_MS = 3_600_000
MAX_FLOAT = Fraction(sys.float_info.max)

Exact = Fraction | Decimal | None
Out = dict[str, tuple[Exact, Fraction | Decimal]]


def num(v: Any) -> float:
    return float(v)


def fits(what: str, x: Fraction | Decimal) -> Fraction | Decimal:
    if abs(Fraction(x)) > MAX_FLOAT:
        raise OracleError("overflow", f"{what} does not fit in a double")
    return x


def finite_arg(what: str, v: Any) -> Fraction:
    f = num(v)
    if not math.isfinite(f):
        raise OracleError("invalid_argument", f"{what} must be finite")
    return Fraction(f)


def rate(r: dict[str, Any]) -> tuple[Fraction, int]:
    """A Rate's (exact value, interval ms); argument checks in binding order."""
    ms = interval_ms(r["interval"])
    v = num(r["value"])
    if not math.isfinite(v):
        raise OracleError("non_finite_rate", repr(v))
    return Fraction(v), ms


def method(m: Any) -> str:
    if m not in ("simple", "compound"):
        raise OracleError("invalid_argument", f"unknown method {m!r}")
    return m


# ---------------------------------------------------------------- Decimal math

def log1p(x: Fraction) -> Decimal:
    """ln(1 + x) to ~70 digits, exact for tiny x (no 1 + x cancellation)."""
    with localcontext() as c:
        c.prec = 80
        d = Decimal(x.numerator) / Decimal(x.denominator)
        if abs(d) < Decimal("1e-12"):
            # x - x²/2 + x³/3 - ...: 7 terms leave error < x^8 < 1e-96 relative
            return sum(((-1) ** (k + 1)) * d**k / k for k in range(1, 8))
        c.prec = 400  # 1 + x must be exact before the log
        one_plus = Decimal(1) + Decimal(x.numerator) / Decimal(x.denominator)
        c.prec = 80
        return one_plus.ln()


def expm1(x: Decimal) -> Decimal:
    with localcontext() as c:
        c.prec = 80
        if abs(x) < Decimal("1e-12"):
            return sum(x**k / math.factorial(k) for k in range(1, 8))
        if x > 800:  # far past the double range; avoid huge Decimal work
            return Decimal("1e400")
        return x.exp() - 1


def dec(x: Fraction) -> Decimal:
    with localcontext() as c:
        c.prec = 80
        return Decimal(x.numerator) / Decimal(x.denominator)


def _compound_scale(result: Decimal, log_terms: Decimal) -> Decimal:
    # d(expm1(L)) = (1 + result) dL; dL is bounded by ~ulp × Σ|log terms| plus
    # the rounding of the period count.
    return abs(result) + (1 + abs(result)) * (abs(log_terms) + 1)


# ------------------------------------------------------------------- functions

def to_interval(a: dict[str, Any]) -> Out:
    v, s = rate(a["rate"])
    t = interval_ms(a["target"])
    x = fits("result", v * t / s)
    return {"value": (x, abs(x)), "intervalMs": (Fraction(t), Fraction(0))}


def normalize(a: dict[str, Any]) -> Out:
    unit = a["unit"]
    if unit not in ("decimal", "percent", "bps"):
        raise OracleError("invalid_argument", f"unknown unit {unit!r}")
    v, ms = rate({"value": a["value"], "interval": a["interval"]})
    x = v / {"decimal": 1, "percent": 100, "bps": 10_000}[unit]
    return {"value": (x, abs(x)), "intervalMs": (Fraction(ms), Fraction(0))}


def annualize(a: dict[str, Any]) -> Out:
    v, ms = rate(a["rate"])
    m = method(a["method"])
    n = Fraction(YEAR_MS, ms)
    if m == "simple":
        x = fits("annual rate", v * n)
        return {"value": (x, abs(x))}
    if v <= -1:
        raise OracleError("invalid_argument", "compound needs rate > -1")
    with localcontext() as c:
        c.prec = 80
        log_total = log1p(v) * dec(n)
        x = fits("annual rate", expm1(log_total))
        return {"value": (x, _compound_scale(x, log_total))}


def deannualize(a: dict[str, Any]) -> Out:
    m = method(a["method"])
    ms = interval_ms(a["interval"])
    annual = finite_arg("annual", a["annual"])
    k = Fraction(ms, YEAR_MS)  # years per interval
    if m == "simple":
        x = fits("rate", annual * k)
        return {"value": (x, abs(x)), "intervalMs": (Fraction(ms), Fraction(0))}
    if annual <= -1:
        raise OracleError("invalid_argument", "compound needs annual > -1")
    with localcontext() as c:
        c.prec = 80
        log_total = log1p(annual) * dec(k)
        x = fits("rate", expm1(log_total))
        return {"value": (x, _compound_scale(x, log_total)), "intervalMs": (Fraction(ms), Fraction(0))}


def annualize_history(a: dict[str, Any]) -> Out:
    rates = [rate(r) for r in a["rates"]]
    m = method(a["method"])
    if not rates:
        raise OracleError("invalid_argument", "empty history")
    years = Fraction(sum(ms for _, ms in rates), YEAR_MS)
    if m == "simple":
        x = fits("annual rate", sum((v for v, _ in rates), Fraction(0)) / years)
        return {"value": (x, sum((abs(v) for v, _ in rates), Fraction(0)) / years)}
    if any(v <= -1 for v, _ in rates):
        raise OracleError("invalid_argument", "compound needs every rate > -1")
    with localcontext() as c:
        c.prec = 80
        logs = [log1p(v) for v, _ in rates]
        log_total = sum(logs, Decimal(0)) / dec(years)
        x = fits("annual rate", expm1(log_total))
        spread_of_logs = sum((abs(g) for g in logs), Decimal(0)) / dec(years)
        return {"value": (x, _compound_scale(x, spread_of_logs))}


def round_trip_cost(a: dict[str, Any]) -> Out:
    legs = [(finite_arg("maker", leg["maker"]), finite_arg("taker", leg["taker"])) for leg in a["legs"]]
    f = Fraction(num(a["makerFraction"]))
    if not legs:
        raise OracleError("invalid_argument", "no legs")
    if not math.isfinite(num(a["makerFraction"])) or not 0 <= f <= 1:
        raise OracleError("invalid_argument", "maker fraction outside 0..=1")
    x = fits("cost", 2 * sum((f * mk + (1 - f) * tk for mk, tk in legs), Fraction(0)) / 10_000)
    scale = 2 * sum((abs(mk) + abs(tk) for mk, tk in legs), Fraction(0)) / 10_000
    return {"value": (x, scale)}


def walk_book(a: dict[str, Any]) -> Out:
    side = a["side"]
    if side not in ("buy", "sell"):
        raise OracleError("invalid_argument", f"unknown side {side!r}")
    q = num(a["qty"])
    if not math.isfinite(q) or q <= 0:
        raise OracleError("invalid_argument", "qty must be > 0")
    levels = a["levels"]
    if not levels:
        raise OracleError("invalid_argument", "empty book")
    book: list[tuple[Fraction, Fraction]] = []
    for p, s in levels:
        p, s = num(p), num(s)
        if not (math.isfinite(p) and math.isfinite(s) and p > 0 and s > 0):
            raise OracleError("invalid_argument", "bad level")
        if book and not (p > book[-1][0] if side == "buy" else p < book[-1][0]):
            raise OracleError("invalid_argument", "book not sorted for side")
        book.append((Fraction(p), Fraction(s)))
    qty, remaining, notional, worst = Fraction(q), Fraction(q), Fraction(0), book[0][0]
    for p, s in book:
        if remaining <= 0:
            break
        take = min(remaining, s)
        notional += take * p
        remaining -= take
        worst = p
    if remaining > 0:
        raise OracleError("insufficient_liquidity", "book too shallow")
    best = book[0][0]
    avg = notional / qty
    slip = (avg - best) / best if side == "buy" else (best - avg) / best
    return {
        "avgPrice": (avg, avg),
        "worstPrice": (worst, worst),
        "slippage": (slip, avg / best),
    }


def breakeven_hours(a: dict[str, Any]) -> Out:
    v, ms = rate(a["rate"])
    cost = finite_arg("cost", a["cost"])
    hourly = v * HOUR_MS / ms
    if cost <= 0:
        return {"value": (Fraction(0), Fraction(0))}
    if hourly <= 0:
        return {"value": (None, Fraction(0))}
    h = cost / hourly
    if h > MAX_FLOAT:
        return {"value": (None, Fraction(0))}
    return {"value": (h, h)}


def net_carry(a: dict[str, Any]) -> Out:
    v, ms = rate(a["rate"])
    hold = interval_ms(a["hold"])
    cost = finite_arg("cost", a["cost"])
    notional = finite_arg("notional", a["notional"])
    if notional < 0:
        raise OracleError("invalid_argument", "notional must be >= 0")
    per_hold = v * hold / ms
    gross = fits("gross", per_hold * notional)
    fees = fits("fees", cost * notional)
    net = fits("net", gross - fees)
    apr = fits("apr", (per_hold - cost) * Fraction(YEAR_MS, hold))
    return {
        "gross": (gross, abs(gross)),
        "fees": (fees, abs(fees)),
        "net": (net, abs(gross) + abs(fees)),
        "apr": (apr, (abs(per_hold) + abs(cost)) * Fraction(YEAR_MS, hold)),
    }


def spread(a: dict[str, Any]) -> Out:
    sv, sm = rate(a["short"])
    lv, lm = rate(a["long"])
    t = min(sm, lm)
    s, l = sv * t / sm, lv * t / lm
    x = fits("spread", s - l)
    return {"value": (x, abs(s) + abs(l)), "intervalMs": (Fraction(t), Fraction(0))}


FUNCTIONS: dict[str, Callable[[dict[str, Any]], Out]] = {
    "to_interval": to_interval,
    "normalize": normalize,
    "annualize": annualize,
    "deannualize": deannualize,
    "annualize_history": annualize_history,
    "round_trip_cost": round_trip_cost,
    "walk_book": walk_book,
    "breakeven_hours": breakeven_hours,
    "net_carry": net_carry,
    "spread": spread,
}


def evaluate(function: str, args: dict[str, Any]) -> Out:
    if function in FUNCTIONS:
        return FUNCTIONS[function](args)
    from . import carry, pnl  # L6 oracles share the same output shape

    return {**pnl.FUNCTIONS, **carry.FUNCTIONS}[function](args)  # type: ignore[return-value]
