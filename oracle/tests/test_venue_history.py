import json
from decimal import localcontext
from fractions import Fraction
from pathlib import Path
from importlib.util import module_from_spec, spec_from_file_location

import pytest

from fundingkit_oracle.venues import recorded

ROOT = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("venue_goldens", ROOT / "oracle/venue_goldens.py")
assert spec and spec.loader
fixtures = module_from_spec(spec)
spec.loader.exec_module(fixtures)


@pytest.mark.parametrize("venue", ["hyperliquid", "binance", "bybit", "okx", "dydx"])
def test_recorded_settlements(venue):
    data = json.loads((ROOT / f"fixtures/golden/venues/{venue}.json").read_bytes())
    with localcontext() as ctx:
        ctx.prec = 60
        assert data == getattr(fixtures, venue)()
    for case in data:
        assert abs(recorded(case) - Fraction(case["expected"])) <= Fraction(case["tolerance"])
