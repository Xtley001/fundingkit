---
description: How OKX calculates perpetual funding, with the formula, settlement interval and a worked example computed by fundingkit.
faq:
  - q: How is the funding rate calculated on OKX?
    a: "OKX settles every 8 hours on most swaps (1h, 2h or 4h on some). The rate is the weighted average premium P plus clamp(0.01% − P, −0.05%, +0.05%), divided by 8/N for an N-hour interval and limited by the instrument's cap. Near the interest rate it is 0.010000% per 8h."
---

# How is funding calculated on OKX?

OKX settles most perpetual swaps **every 8 hours**; some instruments settle every 1, 2 or 4 hours. The rate is `F = (P + clamp(I − P, −0.05%, +0.05%)) / (8 / N)` for an N-hour interval, limited by the instrument's floor and cap. Interest `I` is `0.01%` per 8 hours. Minute premiums are weighted 1 through n over the interval.

Positive funding means longs pay shorts. A short position of notional `N` receives `rate × N` at each settlement; a long pays it.

fundingkit implements this rule as `fundingkit.venues.okx.funding_rate(premium, terms)`. `premium` is the interval's averaged premium index. `terms` holds the interval, the 8-hour interest, and the floor and cap for that symbol.

```python
--8<-- "docs/examples/python/q_funding_okx.py"
```

Output:

```text
--8<-- "docs/examples/python/q_funding_okx.py.out"
```

Inside the band the rate is 0.010000% per 8h. With a 2.0000% premium the example cap of 0.375000% per 8h binds.

Source, verification date and recorded settlements that fundingkit reproduces: [OKX funding](../venues/okx.md). To compare this rate with another venue's, see [8h vs 1h funding](8h-vs-1h.md).
