"""P&L attribution of hedged positions, equity curves and performance metrics.

Attribution splits a position's P&L into ``funding``, ``fees``, ``basis``,
``pricePerp``, ``priceHedge`` and ``slippage``; ``total`` is their sum taken in
that order, so the parts add up to it exactly. Dict keys are camelCase, the same
in every fundingkit runtime. Conventions:

- Sharpe: point-to-point simple returns, zero risk-free rate, sample standard
  deviation (n - 1), annualized by ``sqrt(periods_per_year)``.
- CAGR: ACT/365, ``(last / first) ** (1 / years) - 1``.
- Max drawdown: largest fall from the running peak of equity, as a fraction of
  that peak (0.25 = 25%).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from ._native import pnl_json

__all__ = [
    "attribute",
    "attribute_ledger",
    "cagr",
    "equity_curve",
    "max_drawdown",
    "metrics",
    "pnl_json",
    "sharpe",
]


def _call(function: str, payload: object) -> Any:
    # NaN/Infinity are passed through as JSON tokens the core rejects with invalid_argument.
    return json.loads(pnl_json(function, json.dumps(payload)))


def attribute(position: Mapping[str, Any]) -> dict[str, float]:
    """Attribute one hedged position: ``{"perp": leg, "hedge": leg, "funding", "fees"}``.

    A leg is ``{"quantity" (signed, + long), "entryPrice", "exitPrice"}`` plus
    optional ``"entryReference"``/``"exitReference"`` (mark or mid at the
    decision; default: the fill). ``funding`` is received (+) or paid (-);
    ``fees`` is paid (+) or a net rebate (-).
    """
    return _call("attribute", position)


def attribute_ledger(ledger: Mapping[str, Any]) -> dict[str, Any]:
    """Attribute every position of a :func:`fundingkit.backtest` ledger, and their sum."""
    return _call("attribute_ledger", ledger)


def equity_curve(initial: float, start: int, flows: Sequence[Mapping[str, Any]]) -> list[dict[str, float]]:
    """Equity after each ``{"timestamp", "amount"}`` flow, from ``initial`` at ``start`` (UTC ms)."""
    return _call("equity_curve", {"initial": initial, "start": start, "flows": list(flows)})


def metrics(curve: Sequence[Mapping[str, Any]], periods_per_year: float) -> dict[str, float | None]:
    """``{"sharpe", "cagr", "maxDrawdown"}`` of an equity curve (e.g. a ledger's ``equityCurve``)."""
    return _call("metrics", {"curve": list(curve), "periodsPerYear": periods_per_year})


def sharpe(curve: Sequence[Mapping[str, Any]], periods_per_year: float) -> float | None:
    """Annualized Sharpe ratio; ``None`` with fewer than two returns or zero variance."""
    return metrics(curve, periods_per_year)["sharpe"]


def cagr(curve: Sequence[Mapping[str, Any]]) -> float | None:
    """Compound annual growth rate (ACT/365); ``None`` with no elapsed time."""
    return _call("metrics", {"curve": list(curve), "periodsPerYear": 1})["cagr"]


def max_drawdown(curve: Sequence[Mapping[str, Any]]) -> float:
    """Largest fall from the running equity peak, as a fraction of that peak."""
    m = _call("metrics", {"curve": list(curve), "periodsPerYear": 1})
    return float(m["maxDrawdown"])
