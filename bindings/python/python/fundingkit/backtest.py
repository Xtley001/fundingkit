"""Replay a fixed-quantity cash-and-carry strategy against realized settlements."""

import json
from collections.abc import Mapping, Sequence
from typing import Any

from ._native import backtest_json
from .schema import FundingRate


def backtest(
    rows: Sequence[FundingRate | Mapping[str, object]],
    prices: Sequence[Mapping[str, object]],
    strategy: Mapping[str, object],
) -> dict[str, Any]:
    """Return closed positions and an equity point at each selected settlement."""
    payload = {
        "rows": [r.to_dict() if isinstance(r, FundingRate) else dict(r) for r in rows],
        "prices": [dict(p) for p in prices],
        "strategy": dict(strategy),
    }
    return json.loads(backtest_json(json.dumps(payload, allow_nan=False)))
