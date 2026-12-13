# Recorded funding-carry examples

The examples use the November 2026 Binance BTCUSDT settlements, perp marks and spot prices in `fixtures/raw/binance/2026-11/BTCUSDT-replay.json`. The recorded strategy with a 24-hour maximum hold and zero cooldown makes six round trips. Each open short receives the settlement before the exit decision. The test reference is the public `fundingkit.backtest` ledger and its `fundingkit.pnl.attribute_ledger` attribution.

| Framework | Check in the integrations job |
| --- | --- |
| Backtrader | Executes spot orders at the settlement close, charges spot commission and books the perp cash flows through the broker. A final repeated bar settles the last order. Compares fill timestamps, funding, final position and equity. |
| vectorbt | Runs fixed-quantity spot orders with fees through `Portfolio.from_orders`. Adds the short perp cash flows to the final spot portfolio value. Compares actual portfolio trades, funding, final position and equity. |
| NautilusTrader | Replays each settlement as a spot quote with equal bid and ask. The backtest engine executes market orders and charges commission. Checks fill events, flat position, funding and final quote balance plus the short perp cash flows. |
| Freqtrade | Supplies UTC funding-rate and mark-price frames to the Binance exchange calculator in backtest mode. Checks each trade window and its funding against the ledger. This example exercises Freqtrade's settlement accounting only. |

With the repository's Python binding installed in an active Python 3.12 environment, reproduce each CI group using the following commands in a fresh environment per group.

```sh
python -m pip install pytest backtrader==1.9.78.123 vectorbt==1.2.2
python -m pytest bindings/integrations -k 'rules or backtrader or vectorbt'

python -m pip install pytest nautilus_trader==1.231.0
python -m pytest bindings/integrations -k nautilus

python -m pip install pytest freqtrade==2026.11
python -m pytest bindings/integrations -k freqtrade
```

## Hummingbot example (documentation only)

A Hummingbot script with a ready perpetual connector can normalize its funding quote using the same hourly units as the recorded strategy. Supply the settlement interval for that instrument.

```python
import fundingkit as fk

def hourly_funding(connector, trading_pair, interval_ms):
    info = connector.get_funding_info(trading_pair)
    return fk.to_interval(fk.Rate(float(info.rate), interval_ms), "1h").value
```

Run this inside a configured Hummingbot client. The CI examples use standalone Python environments and recorded market data. There is no Hummingbot client or connector replay in this suite. [Hummingbot sample scripts](https://hummingbot.org/strategies/scripts/examples/)
