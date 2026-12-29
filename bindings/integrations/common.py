"""Recorded data, fundingkit signals and the fundingkit reference ledger shared by the integration examples.

Every example replays the recorded November 2026 Binance BTCUSDT month (8h settlements with mark and
spot prices) through a backtesting framework. The framework holds the spot leg as its own position;
the short perp leg's price P&L, its fees and the funding it receives are booked as cash, because none
of these frameworks models a perp funding settlement on a spot instrument. fundingkit decides when to
enter and exit (``Rules``), and each example checks the framework's result against ``fk.backtest`` on
the same data: the same trades, the same funding and, where fills happen at the bar's price, the same
final equity.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import fundingkit as fk

ROOT = Path(__file__).resolve().parents[2]
REPLAY = ROOT / "fixtures" / "raw" / "binance" / "2026-11" / "BTCUSDT-replay.json"
HOUR_MS = 3_600_000


def load() -> dict[str, Any]:
    """The recorded month: funding ``rows``, spot ``prices`` and the recorded ``strategy``."""
    return json.loads(REPLAY.read_text(encoding="utf-8"))


def strategy() -> dict[str, Any]:
    """The recorded strategy with a 24h hold and no cooldown, so the month has several round trips."""
    s = dict(load()["strategy"])
    s.update(maxHoldMs=24 * HOUR_MS, cooldownMs=0)
    return s


@dataclass(frozen=True)
class Bar:
    """One settlement: when, the perp mark, the spot price and the funding rate settled then."""

    timestamp: int
    mark: float
    spot: float
    rate: float
    interval_ms: int
    hourly: float  # the rate normalized to 1h by fundingkit


def bars() -> list[Bar]:
    data = load()
    spot = {p["timestamp"]: p["spotPrice"] for p in data["prices"]}
    out: list[Bar] = []
    for r in sorted(data["rows"], key=lambda r: r["timestamp"]):
        hourly = fk.to_interval(fk.Rate(r["rate"], r["intervalMs"]), "1h").value
        out.append(Bar(r["timestamp"], r["markPrice"], spot[r["timestamp"]], r["rate"], r["intervalMs"], hourly))
    return out


def reference() -> dict[str, Any]:
    """fundingkit's own ledger for the same data and strategy, with its P&L attribution."""
    data = load()
    ledger = fk.backtest(data["rows"], data["prices"], strategy())
    return {"ledger": ledger, "attribution": fk.pnl.attribute_ledger(ledger)}


@dataclass
class Rules:
    """fundingkit's cash-and-carry decisions, one settlement at a time (the rules ``fk.backtest`` applies).

    ``step`` returns ``"enter"``, ``"exit"`` or ``None`` and, while a position is open, the funding the
    short perp receives at this settlement (``quantity * mark * rate``), which settles before the exit check.
    """

    strategy: dict[str, Any]
    is_open: bool = False
    opened_at: int = 0
    entry_mark: float = 0.0
    last_exit: int | None = None
    trades: list[tuple[int, int]] = field(default_factory=list)

    @property
    def quantity(self) -> float:
        return float(self.strategy["quantity"])

    def perp_fee(self, mark: float) -> float:
        f, m = self.strategy["fees"], self.strategy["makerFraction"]
        return self.quantity * mark * (m * f["makerPerp"] + (1 - m) * f["takerPerp"])

    def step(self, bar: Bar, last: bool) -> tuple[str | None, float]:
        s = self.strategy
        if self.is_open:
            funding = self.quantity * bar.mark * bar.rate
            held = bar.timestamp - self.opened_at
            if bar.hourly <= s["exitPerHour"] or held >= s["maxHoldMs"] or last:
                self.is_open = False
                self.last_exit = bar.timestamp
                self.trades.append((self.opened_at, bar.timestamp))
                return "exit", funding
            return None, funding
        cooled = self.last_exit is None or bar.timestamp - self.last_exit >= s["cooldownMs"]
        if not last and bar.hourly >= s["entryPerHour"] and cooled:
            self.is_open, self.opened_at, self.entry_mark = True, bar.timestamp, bar.mark
            return "enter", 0.0
        return None, 0.0
