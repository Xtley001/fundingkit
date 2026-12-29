"""Each framework example, run on recorded data, must agree with fundingkit's own ledger.

These tests import the frameworks unconditionally: the CI ``integrations`` job installs them, and
a missing framework is a failure, not a skip.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

import common


@pytest.fixture(scope="module")
def ref() -> dict[str, Any]:
    return common.reference()


def check(result: dict[str, Any], ref: dict[str, Any], *, equity: bool) -> None:
    positions = ref["ledger"]["positions"]
    assert len(positions) >= 5
    assert result["trades"] == [(p["openedAt"], p["closedAt"]) for p in positions]
    assert math.isclose(result["funding"], sum(p["funding"] for p in positions), rel_tol=1e-12)
    assert math.isclose(result["funding"], ref["attribution"]["total"]["funding"], rel_tol=1e-12)
    assert result["position"] == 0
    if equity:
        final = ref["ledger"]["equityCurve"][-1]["equity"]
        assert math.isclose(result["equity"], final, rel_tol=0, abs_tol=1e-6), (result["equity"], final)


def test_rules_reproduce_fundingkit_backtest(ref: dict[str, Any]) -> None:
    bars, rules = common.bars(), common.Rules(common.strategy())
    funding = sum(rules.step(b, i == len(bars) - 1)[1] for i, b in enumerate(bars))
    check({"trades": rules.trades, "funding": funding, "position": 0}, ref, equity=False)


def test_backtrader(ref: dict[str, Any]) -> None:
    import backtrader_carry

    check(backtrader_carry.run(), ref, equity=True)


def test_vectorbt(ref: dict[str, Any]) -> None:
    import vectorbt_carry

    check(vectorbt_carry.run(), ref, equity=True)


def test_nautilus(ref: dict[str, Any]) -> None:
    import nautilus_carry

    check(nautilus_carry.run(), ref, equity=True)


def test_freqtrade(ref: dict[str, Any]) -> None:
    import freqtrade_carry

    payments = freqtrade_carry.run()
    for (start, end, funding), p in zip(payments, ref["ledger"]["positions"], strict=True):
        assert (start, end) == (p["openedAt"], p["closedAt"])
        assert math.isclose(funding, p["funding"], rel_tol=1e-12)
    assert math.isclose(sum(p[2] for p in payments), ref["attribution"]["total"]["funding"], rel_tol=1e-12)


def test_hummingbot_connector_quote() -> None:
    import json
    from decimal import Decimal
    from types import SimpleNamespace
    from unittest.mock import Mock

    from hummingbot_carry import hourly_funding

    rows = json.loads(common.REPLAY.read_text(encoding="utf8"), parse_float=Decimal)["rows"]
    connector = Mock(spec=["get_funding_info"])
    for row in rows:
        connector.get_funding_info.return_value = SimpleNamespace(rate=row["rate"])
        actual = hourly_funding(connector, "BTC-USDT", row["intervalMs"])
        expected = row["rate"] * Decimal(3_600_000) / Decimal(row["intervalMs"])
        assert math.isclose(actual, float(expected), rel_tol=1e-12)
    connector.get_funding_info.assert_called_with("BTC-USDT")
    connector.get_funding_info.return_value = SimpleNamespace(rate=Decimal("-0.0008"))
    assert hourly_funding(connector, "BTC-USDT", 28_800_000) == -0.0001
