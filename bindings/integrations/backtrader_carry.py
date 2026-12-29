"""backtrader: a fundingkit funding-carry strategy on the recorded November 2026 BTCUSDT month.

The spot leg is a backtrader position filled at the settlement's close (cheat-on-close) with the
spot taker fee as commission. The short perp leg is booked as cash: funding at each settlement,
its price P&L and its taker fee at exit, its fee at entry. backtrader applies ``add_cash`` and
cheat-on-close fills on the next broker cycle, so the feed ends with one extra bar that repeats
the last settlement's prices and carries no funding; it lets the final exit settle.

Run: ``python bindings/integrations/backtrader_carry.py``
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import backtrader as bt  # type: ignore[import-untyped]

import common


class Settlements(bt.feed.DataBase):  # type: ignore[misc]
    """One bar per funding settlement; ``ts`` keeps the exact millisecond timestamp."""

    lines = ("mark", "rate", "hourly", "ts")

    def __init__(self, bars: list[common.Bar]) -> None:
        super().__init__()
        self._rows = [*bars, bars[-1]]  # trailing sentinel, see the module docstring
        self._i = 0

    def _load(self) -> bool:
        if self._i >= len(self._rows):
            return False
        b, sentinel = self._rows[self._i], self._i == len(self._rows) - 1
        when = datetime.fromtimestamp(b.timestamp / 1000 + (1 if sentinel else 0), tz=timezone.utc)
        self.lines.datetime[0] = bt.date2num(when.replace(tzinfo=None))
        for name in ("open", "high", "low", "close"):
            getattr(self.lines, name)[0] = b.spot
        self.lines.volume[0] = self.lines.openinterest[0] = 0.0
        self.lines.mark[0], self.lines.rate[0], self.lines.hourly[0] = b.mark, b.rate, b.hourly
        self.lines.ts[0] = float(b.timestamp)
        self._i += 1
        return True


class FundingCarry(bt.Strategy):  # type: ignore[misc]
    params = (("rules", None), ("settlements", 0))

    def __init__(self) -> None:
        self.funding = 0.0
        self.fills = []

    def notify_order(self, order) -> None:
        if order.status == order.Completed:
            when = bt.num2date(order.executed.dt).replace(tzinfo=timezone.utc)
            self.fills.append(round(when.timestamp() * 1000))

    def next(self) -> None:
        d, rules = self.data, self.p.rules
        if len(d) > self.p.settlements:
            return  # the sentinel bar
        bar = common.Bar(int(d.ts[0]), d.mark[0], d.close[0], d.rate[0], 0, d.hourly[0])
        action, funding = rules.step(bar, last=len(d) == self.p.settlements)
        self.funding += funding
        self.broker.add_cash(funding)
        if action == "enter":
            self.buy(size=rules.quantity)
            self.broker.add_cash(-rules.perp_fee(bar.mark))
        elif action == "exit":
            self.close()
            self.broker.add_cash(-rules.quantity * (bar.mark - rules.entry_mark) - rules.perp_fee(bar.mark))


def run() -> dict[str, Any]:
    strategy, bars = common.strategy(), common.bars()
    rules = common.Rules(strategy)
    cerebro = bt.Cerebro(stdstats=False)
    cerebro.broker.setcash(float(strategy["initialEquity"]))
    cerebro.broker.set_coc(True)
    cerebro.broker.setcommission(commission=strategy["fees"]["takerSpot"], percabs=True)
    cerebro.adddata(Settlements(bars))
    cerebro.addstrategy(FundingCarry, rules=rules, settlements=len(bars))
    (result,) = cerebro.run()
    return {
        "trades": list(zip(result.fills[::2], result.fills[1::2], strict=True)),
        "funding": result.funding,
        "equity": cerebro.broker.getvalue(),
        "position": result.position.size,
    }


if __name__ == "__main__":
    print(run())
