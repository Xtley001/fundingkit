---
description: How Hyperliquid calculates perpetual funding, with the formula, settlement interval and a worked example computed by fundingkit.
faq:
  - q: How is the funding rate calculated on Hyperliquid?
    a: "Hyperliquid settles hourly. The 8-hour rate is the average premium index P plus clamp(0.01% − P, −0.05%, +0.05%), and one eighth of it is paid each hour, capped at 0.5% per hour. When P is within 0.05% of the 0.01% interest, the hourly rate is 0.001250%."
---

# How is funding calculated on Hyperliquid?

Hyperliquid settles funding **every hour**. The rate uses the 8-hour formula `F = P + clamp(I − P, −0.05%, +0.05%)` with interest `I = 0.01%` per 8 hours, and pays one eighth of it each hour. `P` is the average over the hour of premium samples taken every five seconds. The hourly rate is capped at `±0.5%`.

Positive funding means longs pay shorts. A short position of notional `N` receives `rate × N` at each settlement; a long pays it.

fundingkit implements this rule as `fundingkit.venues.hyperliquid.funding_rate(premium, terms)`. `premium` is the interval's averaged premium index. `terms` holds the interval, the 8-hour interest, and the floor and cap for that symbol.

```python
--8<-- "docs/examples/python/q_funding_hyperliquid.py"
```

Output:

```text
--8<-- "docs/examples/python/q_funding_hyperliquid.py.out"
```

With the premium anywhere inside the band, funding is the interest rate alone: 0.001250% per hour, which is $0.1250 per hour on $10,000. A premium of −0.1200% gives −0.008750% per hour, so shorts pay.

Source, verification date and recorded settlements that fundingkit reproduces: [Hyperliquid funding](../venues/hyperliquid.md). To compare this rate with another venue's, see [8h vs 1h funding](8h-vs-1h.md).
