"""Replay the short perp funding cash flows with Freqtrade's Binance calculator."""

import pandas as pd
from freqtrade.enums import RunMode
from freqtrade.exchange import Binance

import common


def run() -> list[tuple[int, int, float]]:
    bars = common.bars()
    dates = pd.to_datetime([b.timestamp for b in bars], unit="ms", utc=True)
    rules = common.Rules(common.strategy())
    rates = pd.DataFrame({"date": dates, "funding_rate": [b.rate for b in bars]})
    marks = pd.DataFrame({"date": dates, "open": [b.mark for b in bars]})
    for i, bar in enumerate(bars):
        rules.step(bar, last=i == len(bars) - 1)
    exchange = Binance({
        "exchange": {"name": "binance", "enable_ws": False},
        "dry_run": True, "runmode": RunMode.BACKTEST,
        "trading_mode": "futures", "margin_mode": "isolated",
    }, validate=False)
    try:
        frame = exchange.combine_funding_and_mark(rates, marks)
        # Entry follows that bar's settlement. Freqtrade includes both endpoints.
        return [(start, end, exchange.calculate_funding_fees(
            frame, rules.quantity, True, pd.Timestamp(start + 1, unit="ms", tz="UTC"),
            pd.Timestamp(end, unit="ms", tz="UTC"),
        )) for start, end in rules.trades]
    finally:
        exchange.close()


if __name__ == "__main__":
    print(run())
