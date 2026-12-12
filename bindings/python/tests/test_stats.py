import json
from pathlib import Path

import pytest
from fundingkit import Rate, stats
from hypothesis import given
from hypothesis import strategies as st


def test_unchanged_negative_market() -> None:
    rate = Rate(-0.0001, "1h")
    assert stats.regime(rate, rate) == ["COLD", "stable"]


def test_recorded_statistics() -> None:
    root = Path(__file__).resolve().parents[3]
    c = json.loads((root / "fixtures/golden/stats/hyperliquid.json").read_text())
    rows = json.loads((root / c["source"]).read_text())
    history = [Rate(float(r["fundingRate"]), "1h") for r in rows[:c["count"]]]
    assert stats.ema(history, c["span"]).value == pytest.approx(float(c["ema"]), abs=1e-18)
    assert stats.persistence(history, Rate(float(c["threshold"]), "1h")) == c["persistence"]
    assert stats.regime(history[-1], Rate(float(c["previous"]), "1h")) == c["regime"]
    assert stats.drawdown(list(map(float, c["equity"]))) == pytest.approx(float(c["drawdown"]), abs=1e-15)
    assert stats.sharpe(history) == pytest.approx(float(c["sharpe"]), abs=1e-12)
    with pytest.raises(ValueError, match="rate per hour"):
        stats.sharpe([Rate(1, "365d")])


@given(st.lists(st.integers(-100, 100), min_size=1, max_size=80), st.integers(1, 30))
def test_statistics_properties(samples: list[int], span: int) -> None:
    values = [v / 10000 for v in samples]
    history = [Rate(v, "1h") for v in values]
    assert min(values) - 1e-17 <= stats.ema(history, span).value <= max(values) + 1e-17
    expected = next((i for i, v in enumerate(reversed(values)) if v < 0), len(values))
    assert stats.persistence(history, Rate(0, "1h")) == expected
    assert stats.regime(history[0], history[0])[1] == "stable"
    assert stats.sharpe(history) == stats.sharpe([Rate(2 * v, "1h") for v in values])
    equity = [float(101 + v) for v in samples]
    assert stats.drawdown(equity) == stats.drawdown([2 * e for e in equity])
