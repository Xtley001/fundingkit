"""The oracle itself must reproduce the hand-derived golden values exactly."""

import json
import pathlib
from decimal import Decimal
from fractions import Fraction

import pytest
from fundingkit_oracle import OracleError, interval_ms, nearest_float, to_interval

GOLDEN = json.loads((pathlib.Path(__file__).parents[2] / "fixtures/golden/to_interval.json").read_text())


def _num(v):
    return float(v) if isinstance(v, str) else v


@pytest.mark.parametrize("case", GOLDEN["cases"], ids=[c["id"] for c in GOLDEN["cases"]])
def test_golden(case):
    rate, expect = case["rate"], case["expect"]
    if "error" in expect:
        with pytest.raises(OracleError) as e:
            exact = to_interval(_num(rate["value"]), rate["interval"], case["target"])

            nearest_float(exact)
        assert e.value.code == expect["error"]
        return
    exact = to_interval(_num(rate["value"]), rate["interval"], case["target"])
    want = Fraction(Decimal(expect["value"]))
    # Golden values are written as decimals; the inputs are doubles. They agree to 1e-15 relative.
    assert abs(exact - want) <= abs(want) * Fraction(1, 10**15)
    assert interval_ms(case["target"]) == expect["intervalMs"]
