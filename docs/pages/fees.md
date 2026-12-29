---
description: Round-trip trading cost of a hedged funding trade from maker and taker fees in basis points, and order-book slippage.
---

# Fees

`Fees(maker_bps, taker_bps)` is one leg's fee schedule, in basis points per side (1 bp = 0.01%).

`round_trip_cost(legs, maker_fraction)` is the cost of opening and closing every leg once, as a decimal of one leg's notional:

$$\text{cost} = \sum_{\text{legs}} 2 \times \big(f \cdot \text{maker} + (1-f) \cdot \text{taker}\big) / 10^4$$

where $f$ is `maker_fraction`, the share of fills that rest on the book as maker orders.

`walk_book(levels, side, qty)` fills a quantity against one side of an order book of `(price, size)` levels. It returns the average price, the worst price and the slippage against the best level.

```python
--8<-- "docs/examples/python/fees.py"
```

Output:

```text
--8<-- "docs/examples/python/fees.py.out"
```

Fee schedules are inputs, not data: fundingkit does not ship venue fee tiers, because they change with volume and over time.
