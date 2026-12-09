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
