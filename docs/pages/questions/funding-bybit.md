---
description: How Bybit calculates perpetual funding, with the formula, settlement interval and a worked example computed by fundingkit.
faq:
  - q: How is the funding rate calculated on Bybit?
    a: "Bybit settles every 8 hours on most symbols. The rate is the weighted average premium index P plus clamp(0.01% − P, −0.05%, +0.05%), scaled by N/8 for an N-hour interval and bounded by the symbol's limits. Near the interest rate it is 0.010000% per 8h."
---

# How is funding calculated on Bybit?

Bybit settles most perpetuals **every 8 hours**; the interval is per symbol (`fundingIntervalHour`), and a symbol can switch to hourly after hitting its limit. The rate is `F = clamp(P + clamp(I − P, −0.05%, +0.05%)) × (N / 8)` for an N-hour interval, bounded by the symbol's limits. Interest `I` is `0.01%` per 8 hours on most pairs. Minute premiums are weighted by position.

Positive funding means longs pay shorts. A short position of notional `N` receives `rate × N` at each settlement; a long pays it.

fundingkit implements this rule as `fundingkit.venues.bybit.funding_rate(premium, terms)`. `premium` is the interval's averaged premium index. `terms` holds the interval, the 8-hour interest, and the floor and cap for that symbol.

```python
--8<-- "docs/examples/python/q_funding_bybit.py"
```

Output:

```text
--8<-- "docs/examples/python/q_funding_bybit.py.out"
```

Inside the band the rate is 0.010000% per 8h. At a 2.0000% premium the example cap of 0.333000% per 8h binds; the real limit is derived from the symbol's margin tiers, so read it from the venue.

Source, verification date and recorded settlements that fundingkit reproduces: [Bybit funding](../venues/bybit.md). To compare this rate with another venue's, see [8h vs 1h funding](8h-vs-1h.md).
