import sys

from run import check

CASE = {"id": "example", "rate": {"value": 1.0, "interval": 1}, "target": 2}


def test_random_interval_is_checked_against_oracle():
    assert check([CASE], {"rust": {"example": {"value": "2", "intervalMs": 1}}}, False)


def test_finite_max_is_not_overflow():
    case = {**CASE, "rate": {"value": sys.float_info.max, "interval": 2}}
    assert check([case], {"rust": {"example": {"error": "overflow"}}}, False)


def test_missing_output_is_a_failure():
    assert check([CASE], {"rust": {}}, False)


ANN = {"id": "a", "fn": "annualize", "args": {"rate": {"value": 0.0001, "interval": "1h"}, "method": "simple"}}


def test_generic_case_checked_against_oracle():
    assert not check([ANN], {"rust": {"a": {"value": "0.876"}}}, False)
    assert check([ANN], {"rust": {"a": {"value": "0.8760001"}}}, False)


def test_generic_parity_is_bitwise():
    assert check([ANN], {"rust": {"a": {"value": "0.876"}}, "wasm": {"a": {"value": "0.8760000000000001"}}}, False)


def test_generic_golden_mismatch_is_reported():
    case = {**ANN, "expect": {"value": "0.9"}}
    assert any(e.startswith("GOLDEN") for e in check([case], {"rust": {"a": {"value": "0.876"}}}, True))
