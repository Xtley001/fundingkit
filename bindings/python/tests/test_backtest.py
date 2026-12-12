import json
from pathlib import Path
from typing import Any

import pytest
from fundingkit import backtest, backtest_json
from hypothesis import given
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[3]
MONTH = ROOT / "fixtures/raw/binance/2026-11/BTCUSDT-replay.json"
GOLD = ROOT / "fixtures/golden/backtest"


def test_monthly_ledger() -> None:
    payload = json.loads(MONTH.read_text())
    canonical = backtest_json(MONTH.read_text())
    assert canonical == (GOLD / "canonical.json").read_text().rstrip("\n")
    ledger = backtest(**payload)
    assert ledger == json.loads(canonical)
    expected = json.loads((GOLD / "november.json").read_text())
    position, = ledger["positions"]
    for field in ("funding", "fees", "basis", "net"):
        assert round(position[field], 6) == round(float(expected[field]), 6)
    expected_curve = list(map(float, expected["firstFourEquity"]))
    expected_curve.extend([expected_curve[-1]] * expected["remainingFlatSettlements"])
    assert len(expected_curve) == len(ledger["equityCurve"])
    for row, actual, target in zip(payload["rows"], ledger["equityCurve"], expected_curve, strict=True):
        assert actual["timestamp"] == row["timestamp"]
        assert round(actual["equity"], 6) == round(target, 6)


@given(st.integers(2, 50), st.integers(1, 5))
def test_permutation_and_accounting(count: int, quantity: int) -> None:
    payload: dict[str, Any] = json.loads(MONTH.read_text())
    payload["rows"] = payload["rows"][:count]
    payload["strategy"].update(quantity=quantity, cooldownMs=0, maxHoldMs=3600000)
    canonical = backtest_json(json.dumps(payload))
    payload["rows"].reverse()
    payload["prices"].reverse()
    assert backtest_json(json.dumps(payload)) == canonical
    ledger = json.loads(canonical)
    net = sum(p["funding"] + p["basis"] + p["fees"] for p in ledger["positions"])
    assert ledger["equityCurve"][-1]["equity"] == pytest.approx(200000 + net, abs=1e-8)


def test_prediction_and_duplicate_settlement() -> None:
    payload = json.loads(MONTH.read_text())
    expected = backtest(**payload)
    payload["rows"].append(dict(payload["rows"][0], predicted=True))
    assert backtest(**payload) == expected
    payload["rows"][-1]["predicted"] = False
    with pytest.raises(ValueError, match="duplicate"):
        backtest(**payload)


@given(st.integers(1, 20), st.integers(1, 5))
def test_each_component_scales_with_base_quantity(size: int, multiplier: int) -> None:
    payload = json.loads(MONTH.read_text())
    payload["strategy"]["quantity"] = size
    first, = backtest(**payload)["positions"]
    payload["strategy"]["quantity"] *= multiplier
    second, = backtest(**payload)["positions"]
    for k in ("funding", "fees", "basis", "net"):
        assert second[k] == pytest.approx(multiplier * first[k], rel=1e-12)


def test_signal_exit_and_terminal_close() -> None:
    payload = json.loads(MONTH.read_text())
    payload["rows"] = payload["rows"][:4]
    payload["strategy"].update(exitPerHour=0, maxHoldMs=10**9, cooldownMs=0)
    payload["rows"][1]["rate"] = -0.001
    first, second = backtest(**payload)["positions"]
    assert first["reason"] == "threshold"
    assert first["funding"] == -0.001 * first["exitMark"]
    assert second["reason"] == "end"
    assert second["openedAt"] == payload["rows"][2]["timestamp"]
