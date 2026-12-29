"""fundingkit: funding-rate and carry math for perpetual futures.

Every rate carries the interval it applies to, so a 1h rate can never be
mistaken for an 8h one::

    >>> import fundingkit as fk
    >>> fk.to_interval(fk.Rate(0.0001, "1h"), "8h")
    Rate(0.0008, "8h")
"""

from . import carry, data, datasets, margin, pnl, schema, stats
from ._native import (
    Carry,
    Fees,
    Fill,
    FundingkitError,
    FundingTerms,
    FundingVenue,
    Rate,
    annualize,
    annualize_history,
    backtest_json,
    breakeven_hours,
    deannualize,
    net_carry,
    normalize,
    round_trip_cost,
    spread,
    to_interval,
    venues,
    walk_book,
)
from .backtest import backtest
from .data import from_ccxt

__all__ = [
    "Carry",
    "Fees",
    "Fill",
    "FundingTerms",
    "FundingVenue",
    "FundingkitError",
    "Rate",
    "annualize",
    "annualize_history",
    "backtest",
    "backtest_json",
    "breakeven_hours",
    "carry",
    "data",
    "datasets",
    "deannualize",
    "from_ccxt",
    "margin",
    "net_carry",
    "normalize",
    "pnl",
    "round_trip_cost",
    "schema",
    "spread",
    "stats",
    "to_interval",
    "venues",
    "walk_book",
]
