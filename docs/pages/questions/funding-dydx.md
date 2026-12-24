---
description: How dYdX calculates perpetual funding, with the formula, settlement interval and a worked example computed by fundingkit.
faq:
  - q: How is the funding rate calculated on dYdX?
    a: "dYdX settles hourly. The rate is the hour's mean premium divided by 8, plus an hourly interest component that is zero by default, within the market's cap. A 0.0300% premium gives 0.003750% per hour."
---

# How is funding calculated on dYdX?

dYdX v4 settles funding **every hour**. The rate is `F = P / 8 + I`, where `P` is the mean of the hour's accepted premium samples and the interest `I` is hourly (zero by default). The 8-hour cap is set per market from its margin parameters.

Positive funding means longs pay shorts. A short position of notional `N` receives `rate × N` at each settlement; a long pays it.

fundingkit implements this rule as `fundingkit.venues.dydx.funding_rate(premium, terms)`. `premium` is the interval's averaged premium index. `terms` holds the interval, the 8-hour interest, and the floor and cap for that symbol.

```python
--8<-- "docs/examples/python/q_funding_dydx.py"
```

Output:

```text
--8<-- "docs/examples/python/q_funding_dydx.py.out"
```

With zero interest there is no baseline: a 0.0300% premium gives 0.003750% per hour, and a −0.1200% premium gives −0.015000% per hour, so shorts pay.

Source, verification date and recorded settlements that fundingkit reproduces: [dYdX funding](../venues/dydx.md). To compare this rate with another venue's, see [8h vs 1h funding](8h-vs-1h.md).
