"""Replay recorded settlement prices in the NautilusTrader backtest engine."""

from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig
from nautilus_trader.model.currencies import USDT
from nautilus_trader.model.data import QuoteTick
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide
from nautilus_trader.model.objects import Money
from nautilus_trader.test_kit.providers import TestInstrumentProvider
from nautilus_trader.trading.strategy import Strategy

import common


class CarryStrategy(Strategy):
    def __init__(self, instrument, bars, rules):
        super().__init__()
        self.instrument = instrument
        self.rows = {b.timestamp: b for b in bars}
        self.last = bars[-1].timestamp
        self.rules = rules
        self.funding = 0.0
        self.perp_cash = 0.0
        self.fills = []

    def on_start(self):
        self.subscribe_quote_ticks(self.instrument.id)

    def on_quote_tick(self, tick):
        ts = tick.ts_event // 1_000_000
        bar = self.rows[ts]
        action, funding = self.rules.step(bar, ts == self.last)
        self.funding += funding
        self.perp_cash += funding
        if action:
            self.perp_cash -= self.rules.perp_fee(bar.mark)
            if action == "exit":
                self.perp_cash += self.rules.quantity * (self.rules.entry_mark - bar.mark)
            self.submit_order(self.order_factory.market(
                instrument_id=self.instrument.id,
                order_side=OrderSide.BUY if action == "enter" else OrderSide.SELL,
                quantity=self.instrument.make_qty(self.rules.quantity),
            ))

    def on_order_filled(self, event):
        self.fills.append((event.ts_event // 1_000_000, event.order_side))


def run():
    bars, strategy = common.bars(), common.strategy()
    instrument = TestInstrumentProvider.btcusdt_binance()
    engine = BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    try:
        engine.add_venue(venue=instrument.id.venue, oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                         base_currency=None, starting_balances=[Money(strategy["initialEquity"], USDT)])
        engine.add_instrument(instrument)
        # Each settlement supplies one observed spot price. Replay it on both sides
        # with enough size for the fixed order, matching the ledger's fill model.
        ticks = []
        size = instrument.make_qty(strategy["quantity"])
        for bar in bars:
            price = instrument.make_price(bar.spot)
            ts = bar.timestamp * 1_000_000
            ticks.append(QuoteTick(instrument.id, price, price, size, size, ts, ts))
        engine.add_data(ticks)
        actor = CarryStrategy(instrument, bars, common.Rules(strategy))
        engine.add_strategy(actor)
        engine.run()
        buys = [ts for ts, side in actor.fills if side == OrderSide.BUY]
        sells = [ts for ts, side in actor.fills if side == OrderSide.SELL]
        return {"trades": list(zip(buys, sells, strict=True)), "funding": actor.funding,
                "equity": float(engine.portfolio.account(instrument.id.venue).balance_total(USDT)) + actor.perp_cash,
                "position": float(engine.portfolio.net_position(instrument.id))}
    finally:
        engine.dispose()


if __name__ == "__main__":
    print(run())
