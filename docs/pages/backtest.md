---
description: Deterministic cash-and-carry replay against realized funding settlements and prices.
---

# Backtest

`backtest(rows, prices, strategy)` replays a fixed-quantity short-perp / long-spot strategy against realized settlements. It returns closed positions and an equity point at each settlement. Rust: `Replay::run`. Node: `backtest` from `fundingkit/backtest`.

- **Inputs.** Funding rows (the [record schema](https://github.com/Xtley001/fundingkit/tree/main/crates/schema)) and timestamp-matched spot prices. Predictions are filtered out; duplicate settlements or price timestamps are errors.
- **Strategy.** Base quantity, initial equity, hourly entry and exit thresholds, maximum hold and cooldown in milliseconds, maker fraction and fee schedule.
- **Rules.** Settlements credit the open short at mark × quantity × the full interval rate. After each settlement the hourly-equivalent rate can enter at or above the entry threshold, or exit at or below the exit threshold. A position closes on the first observation that reaches the hold limit, or on the last observation. There is at most one trade per observation.
- **Fees.** Each fill pays half of the per-leg round-trip cost at its own notional.
- **Limits.** Fills are assumed at the supplied prices. Liquidity, liquidation and collateral transfers are not simulated.

This example replays all 90 BTCUSDT settlements of November 2026 on Binance:

```python
--8<-- "docs/examples/python/backtest.py"
```

Output:

```text
--8<-- "docs/examples/python/backtest.py.out"
```

The output is canonical JSON and identical in every runtime. Every equity point is checked against an independent decimal fixture.
