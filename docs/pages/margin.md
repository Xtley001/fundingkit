---
description: Hyperliquid maintenance margin, liquidation price and distance, and the perp equity a hedged short needs to survive a price shock.
---

# Margin

`HyperliquidMargin(lower_bounds, max_leverages)` takes one asset's margin table: the notional at which each tier starts, and that tier's maximum leverage.

| Method | What it does |
|---|---|
| `maintenance(notional)` | Maintenance margin: half the initial margin at the tier's maximum leverage. |
| `liquidation_price(mark, qty, equity)` | Mark price at which account equity equals maintenance margin. `qty` is signed (negative = short). `None` if the position cannot be liquidated. |
| `liquidation_distance(mark, qty, equity)` | The same as a fraction of the mark. |
| `required_perp_equity(mark, qty, shock, buffer)` | Equity the perp account needs so the position survives an adverse move of `shock` (0.30 = 30%) with `buffer` of maintenance to spare. |
| `transfer(required, equity, spot_cash, withdrawable)` | How much to move between spot and perp to reach `required`; negative moves back to spot. |

```python
--8<-- "docs/examples/python/margin.py"
```

Output:

```text
--8<-- "docs/examples/python/margin.py.out"
```

The formulas follow Hyperliquid's published margining rules; see [Hyperliquid](venues/hyperliquid.md). Other venues' margin models are not implemented.
