import json
from fractions import Fraction
from pathlib import Path

from fundingkit_oracle.venues import settle


def test_hyperliquid_hourly_settlements():
    path = Path(__file__).resolve().parents[2] / "fixtures/raw/hyperliquid/2026-12-11/funding.json"
    history = json.loads(path.read_text())
    assert len(history) == 25
    for row in history:
        actual = settle("hyperliquid", row["premium"], ".0001", 3600000, "-.005", ".005")
        assert abs(actual - Fraction(row["fundingRate"])) <= Fraction(1, 10**10)
