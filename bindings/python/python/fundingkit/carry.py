"""Carry curve: annual rates over tenor from perp funding, dated-futures basis,
lending/borrow rates and staking yield.

Every rate is annual with an ACT/365 year and an explicit compounding basis:
``"simple"`` (growth 1 + r*t), ``"compound"`` (once a year, (1 + r)**t) or
``"continuous"`` (e**(r*t)). Points are :class:`fundingkit.schema.CarryPoint`.
The carry functions of a single position (``net_carry``, ``breakeven_hours``,
``spread``) stay at the top level of ``fundingkit``.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from ._native import carry_json
from .schema import CarryPoint, FundingRate, FuturesQuote, RateQuote

__all__ = [
    "basis_point",
    "carry_json",
    "convert_rate",
    "curve",
    "funding_point",
    "implied_rate",
    "rate_point",
]

Quote = FundingRate | FuturesQuote | RateQuote | Mapping[str, Any]


def _dict(x: Quote) -> dict[str, Any]:
    return x.to_dict() if isinstance(x, (FundingRate, FuturesQuote, RateQuote)) else dict(x)


def _call(name: str, payload: object) -> Any:
    return json.loads(carry_json(name, json.dumps(payload)))


def implied_rate(spot: float, future: float, tenor_ms: int, compounding: str) -> float:
    """Annual rate implied by growth ``future / spot`` over ``tenor_ms`` to expiry.

    simple: (F/S - 1) * 365d/tenor; compound: (F/S)**(365d/tenor) - 1;
    continuous: ln(F/S) * 365d/tenor. Spot 100, future 101, 91 days: 4.0110%
    simple, 4.0718% compound, 3.9911% continuous.
    """
    return float(_call("implied_rate", {"spot": spot, "future": future, "tenorMs": tenor_ms,
                                        "compounding": compounding})["rate"])


def convert_rate(rate: float, from_: str, to: str, tenor_ms: int) -> float:
    """Restate an annual rate on another compounding basis, same growth over ``tenor_ms``."""
    return float(_call("convert_rate", {"rate": rate, "from": from_, "to": to, "tenorMs": tenor_ms})["rate"])


def funding_point(row: FundingRate | Mapping[str, Any], compounding: str) -> CarryPoint:
    """A funding rate annualized through the core; tenor is its funding interval."""
    return CarryPoint.from_dict(_call("funding_point", {"quote": _dict(row), "compounding": compounding}))


def basis_point(quote: FuturesQuote | Mapping[str, Any], compounding: str) -> CarryPoint:
    """A dated future's implied rate over its index; tenor is the time to expiry."""
    return CarryPoint.from_dict(_call("basis_point", {"quote": _dict(quote), "compounding": compounding}))


def rate_point(quote: RateQuote | Mapping[str, Any], compounding: str) -> CarryPoint:
    """A lending, borrow or staking quote restated on ``compounding``."""
    return CarryPoint.from_dict(_call("rate_point", {"quote": _dict(quote), "compounding": compounding}))


def curve(
    *,
    funding: Iterable[FundingRate | Mapping[str, Any]] = (),
    futures: Iterable[FuturesQuote | Mapping[str, Any]] = (),
    rates: Iterable[RateQuote | Mapping[str, Any]] = (),
    compounding: str = "simple",
) -> list[CarryPoint]:
    """All inputs as points on one basis, sorted by tenor, then source, venue, symbol.

    Any invalid input (an expired future, a bad price) raises instead of being dropped.
    """
    payload = {
        "funding": [_dict(x) for x in funding],
        "futures": [_dict(x) for x in futures],
        "rates": [_dict(x) for x in rates],
        "compounding": compounding,
    }
    return [CarryPoint.from_dict(p) for p in _call("curve", payload)]
