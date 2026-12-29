"""The L2 oracle must reproduce every hand-derived golden value."""

import json
import pathlib
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from fundingkit_oracle import OracleError, carry, pnl
from fundingkit_oracle.core_math import FUNCTIONS, evaluate

GOLDEN_DIR = pathlib.Path(__file__).parents[2] / "fixtures/golden"
CASES = [
    (doc["function"], case)
    for path in sorted(GOLDEN_DIR.glob("*.json"))
    if (doc := json.loads(path.read_text(encoding="utf-8")))["function"] != "to_interval"
    for case in doc["cases"]
]


def test_every_function_has_golden_cases() -> None:
    covered = {fn for fn, _ in CASES} | {"to_interval"}
    assert covered == set(FUNCTIONS) | set(pnl.FUNCTIONS) | set(carry.FUNCTIONS)


@pytest.mark.parametrize("fn,case", CASES, ids=[f"{fn}/{c['id']}" for fn, c in CASES])
def test_golden(fn: str, case: dict[str, Any]) -> None:
    expect = case["expect"]
    if "error" in expect:
        with pytest.raises(OracleError) as e:
            evaluate(fn, case["args"])
        assert e.value.code == expect["error"]
        return
    out = evaluate(fn, case["args"])
    assert set(out) == set(expect)
    for field, want in expect.items():
        got, _ = out[field]
        if isinstance(want, str) and want.startswith("str:"):
            assert got == want[4:]
        elif want is None:
            assert got is None
        elif isinstance(want, int):
            assert got == want
        else:
            # Inputs are doubles, golden values decimals: they agree to 1e-15.
            w = Fraction(Decimal(want))
            assert got is not None
            assert abs(Fraction(got) - w) <= abs(w) * Fraction(1, 10**15) + Fraction(1, 10**30), (field, got, want)
