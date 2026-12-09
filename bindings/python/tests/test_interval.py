import json
import math
import struct
from pathlib import Path
from typing import Any

import pytest
from fundingkit import FundingkitError, Rate, schema, to_interval
from fundingkit_oracle import OracleError, nearest_float
from fundingkit_oracle import to_interval as exact_scale
from hypothesis import given
from hypothesis import strategies as st

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
GOLDEN = json.loads((FIXTURES / "golden/to_interval.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("case", GOLDEN["cases"], ids=[c["id"] for c in GOLDEN["cases"]])
def test_golden(case: dict[str, Any]) -> None:
    data, expect = case["rate"], case["expect"]

    def convert() -> Rate:
        return to_interval(Rate(float(data["value"]), data["interval"]), case["target"])

    if "error" in expect:
        with pytest.raises(FundingkitError) as raised:
            convert()
        assert raised.value.code == expect["error"]
    else:
        result = convert()
        assert math.isclose(result.value, float(expect["value"]), rel_tol=1e-12)
        assert result.interval_ms == expect["intervalMs"]


@given(st.floats(allow_nan=False, allow_infinity=False), st.integers(1, 2**53-1), st.integers(1, 2**53-1))
def test_oracle(value: float, source: int, target: int) -> None:
    try:
        nearest = nearest_float(exact_scale(value, source, target))
    except OracleError as exc:
        with pytest.raises(FundingkitError) as raised:
            to_interval(Rate(value, source), target)
        assert exc.code == raised.value.code == "overflow"
    else:
        result = to_interval(Rate(value, source), target)
        assert result.interval_ms == target
        assert math.copysign(1, result.value) == math.copysign(1, value)
        def bits(x: float) -> int:
            return int.from_bytes(struct.pack(">d", abs(x)), "big")
        assert abs(bits(result.value) - bits(nearest)) <= 2


@pytest.mark.parametrize("interval", [True, False, -1, 2**100, 1.5])
def test_invalid_interval(interval: float) -> None:
    with pytest.raises(FundingkitError) as raised:
        Rate(1, interval)
    assert raised.value.code == "invalid_interval"


def test_whole_float() -> None:
    assert Rate(1, 1000.0).interval == "1s"


@pytest.mark.parametrize("path", sorted((FIXTURES / "schema").glob("*.json")))
def test_schema(path: Path) -> None:
    fixture = json.loads(path.read_text(encoding="utf8"))
    model = getattr(schema, fixture["type"])
    for doc in fixture["valid"]:
        assert model.from_dict(doc).to_dict() == doc
    for doc in fixture["invalid"]:
        with pytest.raises(ValueError):
            model.from_dict(doc)
