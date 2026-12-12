import json
from pathlib import Path

import pytest
from fundingkit.margin import HyperliquidMargin
from hypothesis import given
from hypothesis import strategies as st


def test_recorded_accounts() -> None:
    path = Path(__file__).resolve().parents[3] / "fixtures/golden/margin/hyperliquid.json"
    for c in json.loads(path.read_text()):
        t = HyperliquidMargin([0], [c["maxLeverage"]])
        mark, qty, equity = (float(c[k]) for k in ("mark", "qty", "equity"))
        resolution = 1e-6 / abs(qty) + 1e-10
        assert t.liquidation_price(mark, qty, equity) == pytest.approx(float(c["liquidation"]), abs=resolution)
        assert t.liquidation_distance(mark, qty, equity) == pytest.approx(float(c["distance"]), abs=resolution / mark)
        assert t.maintenance(abs(qty * mark)) == pytest.approx(float(c["maintenance"]), rel=2.3e-16)
        required = t.required_perp_equity(mark, qty, 0.1, 1)
        assert required == pytest.approx(float(c["required"]), rel=2.3e-16)
        assert t.transfer(required, equity, 0, equity) == pytest.approx(float(c["transfer"]), rel=2.3e-16)


@given(st.integers(1, 5000), st.integers(1, 100), st.integers(1, 100))
def test_stressed_balance(mark: int, size: int, pct: int) -> None:
    table = HyperliquidMargin([0, 10000], [20, 5])
    shock = pct / 100
    loss = mark * size * shock
    required = table.required_perp_equity(mark, -size, shock, 0)
    assert required == pytest.approx(loss + table.maintenance(mark * size + loss), rel=1e-12)
    price = table.liquidation_price(mark, -size, required)
    assert price == pytest.approx(mark * (1 + shock), rel=1e-12)
    assert table.liquidation_distance(mark, -size, required) == pytest.approx(shock, rel=1e-12)
    delta = table.transfer(required, required / 2, required, 0)
    assert delta + required / 2 == required


def test_edge_cases() -> None:
    table = HyperliquidMargin([0, 1000], [10, 5])
    assert table.maintenance(1100) == 60
    assert table.liquidation_price(10, 1, 15) is None
    assert table.liquidation_price(10, 1, 0) == 10
    with pytest.raises(ValueError):
        table.transfer(100, 50, 49, 50)
    with pytest.raises(ValueError):
        table.transfer(50, 100, 50, 49)
