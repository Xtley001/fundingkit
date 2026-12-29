"""vectorbt: a fundingkit funding-carry strategy on the recorded November 2026 BTCUSDT month.

vectorbt is vectorized, so fundingkit's rules run over the settlements first and produce two arrays:
spot orders (buy the quantity at entry, sell it at exit, filled at the settlement's spot price with
the spot taker fee) and cash flows for the short perp leg (funding at each settlement, perp fees,
perp price P&L at exit), added to the portfolio value (vectorbt 1.x has no cash-deposit input; the spot orders are fixed
amounts well inside the cash, so the flows cannot change any fill).

Run: ``python bindings/integrations/vectorbt_carry.py``
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import vectorbt as vbt  # type: ignore[import-untyped]

import common


def run() -> dict[str, Any]:
    strategy, bars = common.strategy(), common.bars()
    rules = common.Rules(strategy)
    size = np.zeros(len(bars))
    cash = np.zeros(len(bars))
    funding = 0.0
    for i, bar in enumerate(bars):
        action, f = rules.step(bar, last=i == len(bars) - 1)
        funding += f
        cash[i] += f
        if action == "enter":
            size[i] = rules.quantity
            cash[i] -= rules.perp_fee(bar.mark)
        elif action == "exit":
            size[i] = -rules.quantity
            cash[i] -= rules.quantity * (bar.mark - rules.entry_mark) + rules.perp_fee(bar.mark)
    index = pd.to_datetime([b.timestamp for b in bars], unit="ms", utc=True)
    spot = pd.Series([b.spot for b in bars], index=index)
    pf = vbt.Portfolio.from_orders(
        spot,
        size=pd.Series(size, index=index),
        size_type="amount",
        fees=strategy["fees"]["takerSpot"],
        init_cash=float(strategy["initialEquity"]),
        freq="8h",
    )
    return {
        "trades": [(bars[t["entry_idx"]].timestamp, bars[t["exit_idx"]].timestamp)
                   for t in pf.trades.records_arr],
        "funding": funding,
        "equity": float(pf.final_value()) + float(cash.sum()),
        "position": float(pf.assets().iloc[-1]),
        "orders": int(pf.orders.count()),
    }


if __name__ == "__main__":
    print(run())
