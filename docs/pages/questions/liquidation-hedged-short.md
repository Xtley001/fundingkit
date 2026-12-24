---
description: Liquidation price of a short perpetual hedged with spot on Hyperliquid, and the margin needed to survive a price shock.
faq:
  - q: What is the liquidation price of a short perp hedged with spot?
    a: The spot hedge does not move the perp's liquidation price, because it sits in a different account. Short 1 BTC at 100,000 with 10,000 of perp equity on Hyperliquid liquidates at 108,641.98, 8.64% above the mark, even though the position is delta-neutral overall.
---

# What is the liquidation price of a short perp hedged with spot?

A cash-and-carry trade is delta-neutral, but its two legs live in different accounts. When the price rises the spot leg gains and the short perp loses. The perp is liquidated when its own equity falls to maintenance margin, whatever the spot is worth.

For a short of `q` coins at mark `M` with perp equity `E`, liquidation happens where `E − q × (price − M) = maintenance(q × price)`. fundingkit solves this with the venue's margin tiers.

```python
--8<-- "docs/examples/python/q_liquidation.py"
```

Output:

```text
--8<-- "docs/examples/python/q_liquidation.py.out"
```

With $10,000 of equity behind a $100,000 short, the hedge survives only an 8.64% rise. Surviving a 50% rise with a 10% buffer needs $51,875.10 on the perp side, so $41,875.10 must move over from spot. A carry bot must watch this distance and move collateral before it closes; see [margin](../margin.md).

The margin table here is an example. Read each asset's tiers from the venue. Other venues' margin rules are not implemented in fundingkit.
