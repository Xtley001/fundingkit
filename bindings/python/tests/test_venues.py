"""Every recorded venue settlement through the public Python venue API."""
import json
from pathlib import Path
from typing import TypedDict, cast

import fundingkit as fk
import pytest


class _Required(TypedDict):
    venue: str
    settlement: int | str
    samples: list[str]
    interval: int
    now: int
    interest: str
    floor: str
    cap: str
    multiplier: str
    predict: bool
    expected: str
    tolerance: str


class Case(_Required, total=False):
    damper: str  # Hyperliquid HIP-3 only


GOLDEN = Path(__file__).resolve().parents[3] / "fixtures/golden/venues"
CASES: list[Case] = [c for p in sorted(GOLDEN.glob("*.json")) for c in cast("list[Case]", json.loads(p.read_bytes()))]


def case_id(case: Case) -> str:
    return f"{case['venue']}-{case['settlement']}"


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_recorded_settlement(case: Case) -> None:
    if case["venue"] == "hyperliquid":
        terms = fk.FundingTerms(case["interval"], float(case["interest"]), float(case["floor"]), float(case["cap"]),
                                multiplier=float(case["multiplier"]), damper=float(case.get("damper", "0.0005")))
    else:
        terms = fk.FundingTerms(case["interval"], float(case["interest"]), float(case["floor"]), float(case["cap"]))
    venue: fk.FundingVenue = getattr(fk.venues, case["venue"])
    samples = [float(s) for s in case["samples"]]
    rate = venue.predict_next(samples, 0, case["now"], terms) if case["predict"] else venue.funding_rate(samples[0], terms)
    assert abs(rate.value - float(case["expected"])) <= float(case["tolerance"])
    assert rate.interval_ms == case["interval"]


def test_deployer_settings_are_hyperliquid_only_and_paired() -> None:
    with pytest.raises(fk.FundingkitError):
        fk.venues.binance.funding_rate(0.0, fk.FundingTerms("8h", 0.0001, -0.02, 0.02, multiplier=1.0, damper=0.0005))
    with pytest.raises(fk.FundingkitError):
        fk.FundingTerms("1h", 0.0001, -0.005, 0.005, multiplier=1.0)


def test_every_venue_is_exported() -> None:
    assert {"hyperliquid", "binance", "bybit", "okx", "dydx"} <= set(dir(fk.venues))
