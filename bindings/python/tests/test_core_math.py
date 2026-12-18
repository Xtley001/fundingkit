"""L2 core math through the Python wheel: every golden fixture, plus
Hypothesis differential tests against the exact oracle."""

import json
import math
import sys
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import fundingkit as fk
import pytest
from fundingkit_oracle import OracleError
from fundingkit_oracle.core_math import evaluate
from hypothesis import given
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/parity"))
import python_adapter  # pyright: ignore[reportMissingImports]

run: Callable[[str, dict[str, Any]], dict[str, Any]] = python_adapter.run  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]

CASES = [
    (doc["function"], case)
    for path in sorted((ROOT / "fixtures/golden").glob("*.json"))
    if (doc := json.loads(path.read_text(encoding="utf-8")))["function"] != "to_interval"
    for case in doc["cases"]
]
TOL = Fraction(1, 10**12)


@pytest.mark.parametrize("fn,case", CASES, ids=[f"{fn}/{c['id']}" for fn, c in CASES])
def test_golden(fn: str, case: dict[str, Any]) -> None:
    got = run(fn, case["args"])
    expect = case["expect"]
    if "error" in expect:
        assert got == {"error": expect["error"]}
        return
    assert set(got) == set(expect)
    for field, want in expect.items():
        if want is None or isinstance(want, int) or str(want).startswith("str:"):
            assert got[field] == want
        else:
            assert math.isclose(float(got[field]), float(want), rel_tol=1e-12), (field, got, want)


def agrees(fn: str, args: dict[str, Any]) -> None:
    """The wheel matches the exact oracle within 1e-12 of the error scale."""
    try:
        want = evaluate(fn, args)
    except OracleError as e:
        assert run(fn, args) == {"error": e.code}
        return
    got = run(fn, args)
    assert "error" not in got, (args, got)
    for field, (exact, scale) in want.items():
        g = got[field]
        if exact is None:
            assert g is None
        elif field == "intervalMs":
            assert g == exact
        else:
            err = abs(Fraction(float(g)) - Fraction(exact))
            assert err <= TOL * Fraction(scale) + Fraction(1, 10**300), (fn, args, field, g, float(exact))


UNITS = ["1m", "5m", "1h", "4h", "8h", "1d", "1w"]
rates = st.fixed_dictionaries({"value": st.floats(-0.05, 0.05), "interval": st.sampled_from(UNITS)})
methods = st.sampled_from(["simple", "compound"])
bps = st.floats(-2, 20)


@given(rates, methods)
def test_annualize(r: dict[str, Any], m: str) -> None:
    agrees("annualize", {"rate": r, "method": m})


@given(st.floats(-0.99, 50), methods, st.sampled_from(UNITS))
def test_deannualize(a: float, m: str, i: str) -> None:
    agrees("deannualize", {"annual": a, "method": m, "interval": i})


@given(st.lists(rates, min_size=1, max_size=40), methods)
def test_annualize_history(rs: list[dict[str, Any]], m: str) -> None:
    agrees("annualize_history", {"rates": rs, "method": m})


@given(st.floats(-1e6, 1e6), st.sampled_from(["decimal", "percent", "bps"]), st.sampled_from(UNITS))
def test_normalize(v: float, unit: str, i: str) -> None:
    agrees("normalize", {"value": v, "unit": unit, "interval": i})


@given(st.lists(st.fixed_dictionaries({"maker": bps, "taker": bps}), min_size=1, max_size=4), st.floats(0, 1))
def test_round_trip_cost(legs: list[dict[str, float]], f: float) -> None:
    agrees("round_trip_cost", {"legs": legs, "makerFraction": f})


@given(st.lists(st.tuples(st.floats(0.001, 5), st.floats(0.001, 100)), min_size=1, max_size=30),
       st.sampled_from(["buy", "sell"]), st.floats(0.001, 0.999))
def test_walk_book(steps: list[tuple[float, float]], side: str, frac: float) -> None:
    price, levels = 1000.0, list[list[float]]()
    for dp, size in steps:
        levels.append([price, size])
        price = price + dp if side == "buy" else price - dp
    depth = sum(s for _, s in levels)
    agrees("walk_book", {"levels": levels, "side": side, "qty": depth * frac})


@given(rates, st.floats(-0.01, 0.05))
def test_breakeven_hours(r: dict[str, Any], cost: float) -> None:
    agrees("breakeven_hours", {"rate": r, "cost": cost})


@given(rates, st.sampled_from(UNITS + ["72h", "30d"]), st.floats(-0.01, 0.05), st.floats(0, 1e9))
def test_net_carry(r: dict[str, Any], hold: str, cost: float, notional: float) -> None:
    agrees("net_carry", {"rate": r, "hold": hold, "cost": cost, "notional": notional})


@given(rates, rates)
def test_spread(a: dict[str, Any], b: dict[str, Any]) -> None:
    agrees("spread", {"short": a, "long": b})


def test_reprs_and_types() -> None:
    assert repr(fk.Fees(1.5, 4.5)) == "Fees(maker_bps=1.5, taker_bps=4.5)"
    assert fk.Fees(1.5, 4.5) == fk.Fees(1.5, 4.5)
    f = fk.walk_book([(100, 1), (101, 2)], "buy", 2)
    assert repr(f) == "Fill(avg_price=100.5, worst_price=101.0, slippage=0.005)"
    c = fk.net_carry(fk.Rate(0.0001, "1h"), "72h", 0.0023, 10_000)
    assert repr(c).startswith("Carry(gross=72.0")
    with pytest.raises(fk.FundingkitError) as e:
        fk.Fees(math.nan, 1)
    assert e.value.code == "invalid_argument"
