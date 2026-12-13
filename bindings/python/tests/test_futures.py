"""Dated futures from recorded cassettes, and the carry curve built from them."""

import gzip
import json
from pathlib import Path
from typing import Any

import fundingkit as fk
import pytest
from fundingkit import carry, schema

FIX = Path(__file__).resolve().parents[3] / "fixtures" / "data"
PERP = {"binance": "BTCUSDT", "okx": "BTC-USDT-SWAP"}


def cassette(name: str) -> tuple[Any, int]:
    tape = json.loads(gzip.decompress((FIX / name).read_bytes()))

    def request(path: str, body: dict[str, Any] | None = None, **params: Any) -> Any:
        for call in tape["calls"]:
            if (call["path"], call["body"], call["params"]) == (path, body, params):
                return call["response"]
        raise AssertionError(f"unrecorded call {path} {params}")

    return request, tape["time"]


def futures(venue: str, base: str | None = None) -> list[schema.FuturesQuote]:
    request, _ = cassette(f"{venue}-futures.json.gz")
    return fk.data.adapter(venue, request=request).futures(base)


@pytest.mark.parametrize("venue", PERP)
def test_recorded_futures_are_schema_valid(venue: str) -> None:
    quotes = futures(venue)
    assert quotes
    for q in quotes:
        assert schema.FuturesQuote.from_dict(q.to_dict()) == q
        assert q.venue == venue and q.expiry > q.timestamp and q.price > 0 and q.index_price > 0
    assert [(q.expiry, q.symbol) for q in quotes] == sorted((q.expiry, q.symbol) for q in quotes)
    # Both margin types are present: coin-margined (inverse) and linear.
    assert {q.inverse for q in quotes} == {True, False}
    btc = futures(venue, "BTC")
    assert btc and all(q.base == "BTC" for q in btc) and len(btc) < len(quotes)


def test_binance_covers_usd_m_and_coin_m_quarterlies() -> None:
    quotes = futures("binance", "BTC")
    assert {(q.quote, q.inverse) for q in quotes} == {("USDT", False), ("USD", True)}
    assert all(q.symbol.rsplit("_", 1)[1].isdigit() for q in quotes)


def test_okx_skips_expiring_perpetuals() -> None:
    assert not [q for q in futures("okx") if "_XPERP" in q.symbol]


def test_other_venues_have_no_dated_futures() -> None:
    with pytest.raises(ValueError):
        fk.data.adapter("hyperliquid", request=lambda path, body=None, **params: None).futures()


@pytest.mark.parametrize("venue", PERP)
@pytest.mark.parametrize("basis", ["simple", "compound", "continuous"])
def test_carry_curve_from_cassettes(venue: str, basis: str) -> None:
    request, now = cassette(f"{venue}-current.json.gz")
    perp = fk.data.adapter(venue, request=request, clock=lambda: now).current_rates(PERP[venue])
    quotes = futures(venue, "BTC")
    lend = {"source": "lending", "venue": "example", "asset": "USDT", "rate": 0.05,
            "compounding": "compound", "tenorMs": 86_400_000, "timestamp": now}
    points = carry.curve(funding=perp, futures=quotes, rates=[lend], compounding=basis)
    assert len(points) == len(perp) + len(quotes) + 1
    for p in points:
        assert schema.CarryPoint.from_dict(p.to_dict()) == p
        assert p.compounding == basis
    tenors = [p.tenor_ms for p in points]
    assert tenors == sorted(tenors)
    assert points[0].source == "funding"
    # Each basis point is the core implied rate of its own quote.
    by_symbol = {q.symbol: q for q in quotes}
    for p in points:
        if p.source == "basis":
            q = by_symbol[p.symbol]
            assert p.rate == carry.implied_rate(q.index_price, q.price, q.expiry - q.timestamp, basis)
