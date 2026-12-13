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


ATT = {"id": "p", "fn": "pnl_attribute", "args": {
    "perp": {"quantity": -1.5, "entryPrice": 100.75, "exitPrice": 110.25, "entryReference": 101, "exitReference": 110},
    "hedge": {"quantity": 2, "entryPrice": 100.5, "exitPrice": 109.5, "entryReference": 100, "exitReference": 110},
    "funding": 3, "fees": 1.25}}
GOOD = {"funding": "3.0", "fees": "-1.25", "basis": "1.5", "pricePerp": "0.0", "priceHedge": "5.0",
        "slippage": "-2.75", "total": "5.5"}


def test_attribution_checked_against_cash_oracle_and_parts_sum():
    assert not check([ATT], {"rust": {"p": GOOD}}, False)
    # parts that no longer sum to the total are reported even if each is close to the oracle
    bad = {**GOOD, "total": "5.500000000000001"}
    assert any(e.startswith("PARTS") for e in check([ATT], {"rust": {"p": bad}}, False))
