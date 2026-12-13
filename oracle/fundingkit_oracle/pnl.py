"""Reference oracle for ``fundingkit.pnl`` (L6), exact ``Fraction`` arithmetic.

Attribution is checked two ways: each part from its own definition, and the
total from the **cash** P&L ``funding - fees + sum(q * (exit fill - entry fill))``,
an independent formula. The oracle asserts the parts sum exactly to the cash
P&L, so the decomposition is proven an identity on every case it sees.

Outputs are flat ``{"field": (exact, scale)}`` like ``core_math``; nested
results use dotted keys (``"total.basis"``, ``"positions.0.fees"``).
"""

from __future__ import annotations

import math
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

from . import OracleError

YEAR_MS = 365 * 86_400_000
PARTS = ("funding", "fees", "basis", "pricePerp", "priceHedge", "slippage")


def _finite(what: str, v: Any) -> Fraction:
    if v is None or isinstance(v, bool) or not math.isfinite(float(v)):
        raise OracleError("invalid_argument", f"{what} must be finite")
    return Fraction(float(v))


def _price(what: str, v: Any) -> Fraction:
    x = _finite(what, v)
    if x <= 0:
        raise OracleError("invalid_argument", f"{what} must be positive")
    return x


def _leg(name: str, leg: dict[str, Any]) -> tuple[Fraction, Fraction, Fraction, Fraction, Fraction]:
    q = _finite(f"{name} quantity", leg["quantity"])
    f0 = _price("entry", leg["entryPrice"])
    f1 = _price("exit", leg["exitPrice"])
    r0 = _price("entry ref", leg.get("entryReference", leg["entryPrice"]))
    r1 = _price("exit ref", leg.get("exitReference", leg["exitPrice"]))
    return q, f0, f1, r0, r1


def attribution(position: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    qp, pf0, pf1, pr0, pr1 = _leg("perp", position["perp"])
    qh, hf0, hf1, hr0, hr1 = _leg("hedge", position["hedge"])
    funding = _finite("funding", position["funding"])
    fees = _finite("fees", position["fees"])
    dp, dh = pr1 - pr0, hr1 - hr0
    matched = min(abs(qp), abs(qh)) if qp * qh < 0 else Fraction(0)
    s = 1 if qh > 0 else -1
    basis = s * matched * (dh - dp)
    price_perp = (qp + s * matched) * dp
    price_hedge = (qh - s * matched) * dh
    slippage = qp * ((pf1 - pr1) - (pf0 - pr0)) + qh * ((hf1 - hr1) - (hf0 - hr0))
    cash = funding - fees + qp * (pf1 - pf0) + qh * (hf1 - hf0)
    assert funding - fees + basis + price_perp + price_hedge + slippage == cash, "decomposition is not an identity"
    p_ref, h_ref = pr0 + pr1, hr0 + hr1
    p_all, h_all = p_ref + pf0 + pf1, h_ref + hf0 + hf1
    scales = {
        "funding": abs(funding),
        "fees": abs(fees),
        "basis": matched * (p_ref + h_ref),
        "pricePerp": (abs(qp) + matched) * p_ref,
        "priceHedge": (abs(qh) + matched) * h_ref,
        "slippage": abs(qp) * p_all + abs(qh) * h_all,
    }
    exact = {
        "funding": funding,
        "fees": -fees,
        "basis": basis,
        "pricePerp": price_perp,
        "priceHedge": price_hedge,
        "slippage": slippage,
    }
    out = {k: (exact[k], scales[k]) for k in PARTS}
    out["total"] = (cash, sum(scales.values(), Fraction(0)))
    return out


def attribute(a: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    return attribution(a)


def attribute_ledger(a: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    out: dict[str, tuple[Fraction, Fraction]] = {}
    totals = {k: (Fraction(0), Fraction(0)) for k in (*PARTS, "total")}
    for i, p in enumerate(a["positions"]):
        if p["reason"] not in ("threshold", "hold", "end"):
            raise OracleError("invalid_argument", f"unknown exit reason {p['reason']!r}")
        q = p["quantity"]
        position = {
            "perp": {"quantity": -q, "entryPrice": p["entryMark"], "exitPrice": p["exitMark"]},
            "hedge": {"quantity": q, "entryPrice": p["entrySpot"], "exitPrice": p["exitSpot"]},
            "funding": p["funding"],
            "fees": -p["fees"],
        }
        for k, (x, scale) in attribution(position).items():
            out[f"positions.{i}.{k}"] = (x, scale)
            totals[k] = (totals[k][0] + x, totals[k][1] + scale)
    for k, v in totals.items():
        out[f"total.{k}"] = v
    return out


def equity_curve(a: dict[str, Any]) -> dict[str, tuple[Fraction, Fraction]]:
    equity = _finite("initial", a["initial"])
    scale = abs(equity)
    points: list[tuple[int, Fraction, Fraction]] = [(a["start"], equity, scale)]
    for f in a["flows"]:
        if f["timestamp"] < points[-1][0]:
            raise OracleError("invalid_argument", "flows out of order")
        x = _finite("amount", f["amount"])
        equity += x
        scale += abs(x)
        if f["timestamp"] == points[-1][0]:
            points[-1] = (f["timestamp"], equity, scale)
        else:
            points.append((f["timestamp"], equity, scale))
    out: dict[str, tuple[Fraction, Fraction]] = {}
    for i, (t, e, sc) in enumerate(points):
        out[f"{i}.timestamp"] = (Fraction(t), Fraction(0))
        out[f"{i}.equity"] = (e, sc)
    return out


def _dec(x: Fraction) -> Decimal:
    return Decimal(x.numerator) / Decimal(x.denominator)


def metrics(a: dict[str, Any]) -> dict[str, tuple[Fraction | None, Fraction]]:
    ppy = _finite("periodsPerYear", a["periodsPerYear"])
    if ppy <= 0:
        raise OracleError("invalid_argument", "periodsPerYear must be positive")
    curve = a["curve"]
    if not curve:
        raise OracleError("invalid_argument", "empty equity curve")
    eq = [_finite("equity", p["equity"]) for p in curve]
    if any(e <= 0 for e in eq):
        raise OracleError("invalid_argument", "equity must be positive")
    out: dict[str, tuple[Fraction | None, Fraction]] = {}
    with localcontext() as c:
        c.prec = 80
        returns = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq))]
        if len(returns) < 2:
            out["sharpe"] = (None, Fraction(0))
        else:
            n = len(returns)
            mean = sum(returns, Fraction(0)) / n
            var = sum(((r - mean) ** 2 for r in returns), Fraction(0)) / (n - 1)
            if var == 0:
                out["sharpe"] = (None, Fraction(0))
            else:
                sd = _dec(var).sqrt()
                root = _dec(ppy).sqrt()
                sharpe = _dec(mean) / sd * root
                # Float error is relative to the size of the returns, not their mean.
                avg_abs = sum((abs(r) for r in returns), Fraction(0)) / n
                scale = Fraction(abs(sharpe)) + 10 * Fraction(_dec(avg_abs) / sd * root) + 1
                out["sharpe"] = (Fraction(sharpe), scale)
        elapsed = abs(curve[-1]["timestamp"] - curve[0]["timestamp"])
        if elapsed == 0:
            out["cagr"] = (None, Fraction(0))
        else:
            years = Fraction(elapsed, YEAR_MS)
            log = _dec(eq[-1] / eq[0]).ln() / _dec(years)
            g = log.exp() - 1
            out["cagr"] = (Fraction(g), Fraction(abs(g)) + (1 + Fraction(abs(g))) * (1 + Fraction(abs(log))))
    peak, deepest = eq[0], Fraction(0)
    for e in eq:
        peak = max(peak, e)
        deepest = max(deepest, 1 - e / peak)
    out["maxDrawdown"] = (deepest, Fraction(1) + deepest)
    return out


FUNCTIONS = {
    "pnl_attribute": attribute,
    "pnl_attribute_ledger": attribute_ledger,
    "pnl_equity_curve": equity_curve,
    "pnl_metrics": metrics,
}
