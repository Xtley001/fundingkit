import math

import fundingkit as fk
import pytest
from fundingkit import carry, schema
from hypothesis import given
from hypothesis import strategies as st

DAY = 86_400_000


def test_hand_worked_implied_rate() -> None:
    assert math.isclose(carry.implied_rate(100, 101, 91 * DAY, "simple"), 0.04010989010989011, rel_tol=1e-15)
    assert math.isclose(carry.implied_rate(100, 101, 91 * DAY, "compound"), 0.04071780033298953, rel_tol=1e-15)
    assert math.isclose(carry.implied_rate(100, 101, 91 * DAY, "continuous"), 0.03991066770776209, rel_tol=1e-15)
    with pytest.raises(fk.FundingkitError) as e:
        carry.implied_rate(100, 101, 0, "simple")
    assert e.value.code == "invalid_argument"
    assert fk.carry is carry


def test_curve_returns_schema_points_sorted_by_tenor() -> None:
    funding = schema.FundingRate.from_dict(
        {"venue": "binance", "symbol": "BTCUSDT", "base": "BTC", "quote": "USDT", "rate": 0.0001,
         "intervalMs": 8 * 3_600_000, "timestamp": 1})
    future = {"venue": "okx", "symbol": "BTC-USD-261225", "base": "BTC", "quote": "USD", "expiry": 1 + 91 * DAY,
              "price": 101.0, "indexPrice": 100.0, "timestamp": 1, "inverse": True}
    lend = schema.RateQuote.from_dict({"source": "lending", "venue": "aave", "asset": "USDC", "rate": 0.05,
                                       "compounding": "compound", "tenorMs": DAY, "timestamp": 1})
    points = carry.curve(funding=[funding], futures=[future], rates=[lend], compounding="simple")
    assert all(isinstance(p, schema.CarryPoint) for p in points)
    assert [p.tenor_ms for p in points] == [8 * 3_600_000, DAY, 91 * DAY]
    assert points[0].rate == fk.annualize(fk.Rate(0.0001, "8h"), "simple")
    assert points[2].expiry == 1 + 91 * DAY
    assert carry.basis_point(future, "simple") == points[2]


@given(st.floats(-0.5, 5), st.sampled_from(["simple", "compound", "continuous"]),
       st.sampled_from(["simple", "compound", "continuous"]), st.integers(1, 3650 * DAY))
def test_conversion_round_trips(rate: float, a: str, b: str, tenor: int) -> None:
    try:
        there = carry.convert_rate(rate, a, b, tenor)
        back = carry.convert_rate(there, b, a, tenor)
    except fk.FundingkitError as e:
        assert e.code in ("invalid_argument", "overflow")
        return
    assert math.isclose(back, rate, rel_tol=1e-9, abs_tol=1e-12)
