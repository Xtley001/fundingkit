---
description: How many hours a funding trade must be held before funding pays back the trading fees, with maker and taker cases.
faq:
  - q: How long until a funding trade breaks even after fees?
    a: Divide the round-trip cost by the hourly funding rate. Opening and closing a short perp and a long spot on Hyperliquid's tier-0 taker fees costs 0.2300% of notional; at 0.001250% per hour that takes 184.0 hours (7.7 days). Resting half the fills as maker cuts it to 136.0 hours.
---

# How long until a funding trade breaks even after fees?

A hedged funding trade pays fees four times: open and close, on both legs. Funding earns back that cost over time:

`break-even hours = round-trip cost / funding rate per hour`

If the rate is zero or negative the trade never breaks even, and fundingkit returns `None` instead of a negative or infinite number.

```python
--8<-- "docs/examples/python/q_breakeven.py"
```

Output:

```text
--8<-- "docs/examples/python/q_breakeven.py.out"
```

At the baseline rate a fully taker round trip of 0.2300% needs 184.0 hours. Maker fills shorten it to 88.0 hours. At 0.05% per 8 hours it takes 36.8 hours. Because rates move, a trade that only breaks even after a week is exposed to the rate falling first; see [the backtest](../backtest.md) for realized histories.

`round_trip_cost(legs, maker_fraction)` takes fees in basis points per side for each leg; see [fees](../fees.md).
