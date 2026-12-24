---
description: How Binance calculates perpetual funding, with the formula, settlement interval and a worked example computed by fundingkit.
faq:
  - q: How is the funding rate calculated on Binance?
    a: "Binance settles every 8 hours on most symbols (4h, 2h or 1h on some). The rate is the weighted average premium index P plus clamp(0.01% − P, −0.05%, +0.05%), scaled by interval hours / 8 and bounded by the symbol's cap. When P is close to the interest, the rate is 0.010000% per 8h."
---

# How is funding calculated on Binance?

Binance settles most USDⓈ-M perpetuals **every 8 hours**; some symbols settle every 4, 2 or 1 hours. The rate is `F = clamp(P + clamp(I − P, −0.05%, +0.05%)) × (interval hours / 8)`, bounded by the symbol's floor and cap. Interest `I` is usually `0.01%` per 8 hours. `P` is a time-weighted average of five-second premium samples, with later samples weighted more, except on 1-hour symbols, where samples are equally weighted.

Positive funding means longs pay shorts. A short position of notional `N` receives `rate × N` at each settlement; a long pays it.

fundingkit implements this rule as `fundingkit.venues.binance.funding_rate(premium, terms)`. `premium` is the interval's averaged premium index. `terms` holds the interval, the 8-hour interest, and the floor and cap for that symbol.

```python
--8<-- "docs/examples/python/q_funding_binance.py"
```

Output:

```text
--8<-- "docs/examples/python/q_funding_binance.py.out"
```

Inside the band the rate is 0.010000% per 8h, which is $1.0000 per settlement on $10,000, or 0.001250% per hour. The per-hour column matches Hyperliquid's because both use the same interest rate: compare per-hour rates, never the raw numbers the venues display.

Source, verification date and recorded settlements that fundingkit reproduces: [Binance funding](../venues/binance.md). To compare this rate with another venue's, see [8h vs 1h funding](8h-vs-1h.md).
