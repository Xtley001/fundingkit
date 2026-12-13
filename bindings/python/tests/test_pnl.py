import json
import math
from pathlib import Path

import fundingkit as fk
import pytest
from fundingkit import pnl
from hypothesis import given
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[3]
MONTH = ROOT / "fixtures/raw/binance/2026-11/BTCUSDT-replay.json"

WORKED = {
    "perp": {"quantity": -1.5, "entryPrice": 100.75, "exitPrice": 110.25, "entryReference": 101, "exitReference": 110},
    "hedge": {"quantity": 2, "entryPrice": 100.5, "exitPrice": 109.5, "entryReference": 100, "exitReference": 110},
    "funding": 3,
    "fees": 1.25,
}


def parts(a: dict[str, float]) -> float:
    return a["funding"] + a["fees"] + a["basis"] + a["pricePerp"] + a["priceHedge"] + a["slippage"]


def test_hand_worked_example() -> None:
    assert pnl.attribute(WORKED) == {
        "funding": 3.0, "fees": -1.25, "basis": 1.5, "pricePerp": 0.0,
        "priceHedge": 5.0, "slippage": -2.75, "total": 5.5,
    }
    assert fk.pnl is pnl


def test_november_ledger_reproduces_totals() -> None:
    ledger = json.loads(fk.backtest_json(MONTH.read_text()))
    out = pnl.attribute_ledger(ledger)
    (p,) = ledger["positions"]
    for a in (out["positions"][0], out["total"]):
        assert (a["funding"], a["fees"], a["basis"], a["total"]) == (p["funding"], p["fees"], p["basis"], p["net"])


prices = st.floats(0.01, 1e5)
legs = st.fixed_dictionaries({
    "quantity": st.floats(-1e3, 1e3), "entryPrice": prices, "exitPrice": prices,
    "entryReference": prices, "exitReference": prices,
})


@given(legs, legs, st.floats(-1e4, 1e4), st.floats(-10, 1e3))
def test_parts_sum_bitwise(perp: dict[str, float], hedge: dict[str, float], funding: float, fees: float) -> None:
    a = pnl.attribute({"perp": perp, "hedge": hedge, "funding": funding, "fees": fees})
    assert parts(a) == a["total"]


def test_metrics_and_curve() -> None:
    curve = pnl.equity_curve(100, 0, [{"timestamp": 0, "amount": 10}, {"timestamp": 5, "amount": -5}])
    assert curve == [{"timestamp": 0, "equity": 110.0}, {"timestamp": 5, "equity": 105.0}]
    c = [{"timestamp": 0, "equity": 100}, {"timestamp": 730 * 86_400_000, "equity": 200}]
    assert math.isclose(pnl.cagr(c) or 0, math.sqrt(2) - 1, rel_tol=1e-14)
    assert pnl.max_drawdown([{"timestamp": i, "equity": e} for i, e in enumerate([100, 120, 90])]) == 0.25
    assert pnl.sharpe(c, 1) is None
    m = pnl.metrics(c, 1)
    assert m["maxDrawdown"] == 0.0 and m["sharpe"] is None
    with pytest.raises(fk.FundingkitError) as e:
        pnl.attribute({**WORKED, "fees": math.nan})
    assert e.value.code == "invalid_argument"
