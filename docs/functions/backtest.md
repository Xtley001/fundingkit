# Deterministic cash-and-carry replay

Call `fundingkit.backtest(rows, prices, strategy)` in Python or import `backtest` from `fundingkit/backtest` in Node. The Rust entry point is `Replay::run`. For canonical UTF-8 output, pass the JSON object with fields `rows`, `prices` and `strategy` to `backtest_json` (JS `backtestJson`). All bindings use the Rust serializer.

Use B.4 funding rows and timestamp-matched spot prices for the selected venue and symbol. Include a perp mark in the row or supply a `perpMark` quote override. The quote currency and quantity units of both legs must match. Supply traded hedge prices, including any depeg. Filtering excludes predictions. Settlement order is chronological, and duplicate selected settlements or duplicate price timestamps raise errors.

The strategy sets base quantity, initial equity, decimal hourly entry and exit thresholds, maximum hold and cooldown in milliseconds, maker fraction and the B.4 fee schedule. Settlements credit the existing short at mark times quantity times its full interval rate. After settlement the hourly-equivalent signal can enter at or above entry or exit at or below exit. A position closes on the first observation reaching the hold limit or on the last observation. Cooldown starts on close. There is at most one trade action per observation. Provide complete realized histories; missing settlements cannot be reconstructed.

Each fill pays half the per-leg round-trip cost at its own execution notional. Fees in the ledger are signed. Basis P&L equals quantity times the change in spot minus the change in perp. Equity includes accrued funding, paid fees and marked basis at every settlement. This is a fixed-quantity attribution simulation with assumed fills at supplied prices. It does not simulate liquidity, liquidation or collateral transfers.

## November 2026 golden

The fixture pairs all 90 BTCUSDT November settlements with that UTC hour's opening perp mark and traded spot candle. The open is a price proxy at settlements delayed by milliseconds. The test assumes taker fees of 5 and 10 bps per side on perp and spot respectively.

The first observed rate opens one BTC after settlement. The next three payments are 7.793010, 7.795092810145 and 7.831433068216 USDT. At the fourth observation the 20-hour hold expires. Spot gained 771.99, while the short lost 785.81949883 on its mark. Entry fees were 116.346275591665 and exit fees 117.511175341080. The resulting equity is 199775.732586115616 USDT. The 31-day cooldown keeps the other 86 observations flat. The independent decimal fixture checks every equity point.

Archives: [BTC funding](https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip), [perp mark](https://data.binance.vision/data/futures/um/monthly/markPriceKlines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip), [spot prices](https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip).
