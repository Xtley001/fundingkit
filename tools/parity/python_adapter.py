"""Python parity adapter: run shared cases through the installed `fundingkit` wheel.

Input `{"cases": [{"id", "fn", "args"}]}`; output `{"<id>": {...} | {"error": code}}`,
the same shape as every other adapter (see tools/parity/src/dispatch.rs).
"""

from __future__ import annotations

import json
import sys
from typing import Any

import fundingkit as fk


def number(v: Any) -> float:
    return float(v)


def rate(r: dict[str, Any]) -> fk.Rate:
    return fk.Rate(number(r["value"]), r["interval"])


def _rate_out(r: fk.Rate) -> dict[str, Any]:
    return {"value": repr(r.value), "intervalMs": r.interval_ms}


def call(fn: str, a: dict[str, Any]) -> dict[str, Any]:
    if fn == "to_interval":
        return _rate_out(fk.to_interval(rate(a["rate"]), a["target"]))
    if fn == "normalize":
        return _rate_out(fk.normalize(number(a["value"]), a["unit"], a["interval"]))
    if fn == "annualize":
        return {"value": repr(fk.annualize(rate(a["rate"]), a["method"]))}
    if fn == "deannualize":
        return _rate_out(fk.deannualize(number(a["annual"]), a["method"], a["interval"]))
    if fn == "annualize_history":
        return {"value": repr(fk.annualize_history([rate(r) for r in a["rates"]], a["method"]))}
    if fn == "round_trip_cost":
        legs = [fk.Fees(number(leg["maker"]), number(leg["taker"])) for leg in a["legs"]]
        return {"value": repr(fk.round_trip_cost(legs, number(a["makerFraction"])))}
    if fn == "walk_book":
        levels = [(number(p), number(s)) for p, s in a["levels"]]
        f = fk.walk_book(levels, a["side"], number(a["qty"]))
        return {"avgPrice": repr(f.avg_price), "worstPrice": repr(f.worst_price), "slippage": repr(f.slippage)}
    if fn == "breakeven_hours":
        h = fk.breakeven_hours(rate(a["rate"]), number(a["cost"]))
        return {"value": None if h is None else repr(h)}
    if fn == "net_carry":
        c = fk.net_carry(rate(a["rate"]), a["hold"], number(a["cost"]), number(a["notional"]))
        return {"gross": repr(c.gross), "fees": repr(c.fees), "net": repr(c.net), "apr": repr(c.apr)}
    if fn == "spread":
        return _rate_out(fk.spread(rate(a["short"]), rate(a["long"])))
    raise ValueError(f"unknown function {fn}")


def run(fn: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        return call(fn, args)
    except fk.FundingkitError as e:
        return {"error": e.code}


def main(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    json.dump({c["id"]: run(c["fn"], c["args"]) for c in cases}, sys.stdout)


if __name__ == "__main__":
    main(sys.argv[1])
