---
description: Convert a perpetual funding rate to APR and APY correctly, for any settlement interval, with fundingkit.
faq:
  - q: How do I convert a funding rate to APR?
    a: Multiply the rate by the number of its intervals in a year. A rate of 0.01% per 8 hours is 1,095 payments a year, so the APR is 10.9500%. APY assumes each payment is reinvested and gives 11.5714%.
  - q: What is the difference between funding APR and APY?
    a: "APR scales linearly, rate × periods per year, and is what venues display. APY compounds every payment: (1 + rate) ^ periods − 1. For 0.01% per 8 hours: APR 10.9500%, APY 11.5714%."
---

# How do I convert a funding rate to APR or APY?

A funding rate is meaningless without its interval. First fix the interval, then annualize:

- **APR (simple)** `= rate × intervals per year`. Venues display this.
- **APY (compound)** `= (1 + rate) ^ intervals per year − 1`. This assumes every payment is reinvested at the same rate.

A year is 365 days in both: `1,095` 8-hour periods, `8,760` hours.

```python
--8<-- "docs/examples/python/q_apr_apy.py"
```

Output:

```text
--8<-- "docs/examples/python/q_apr_apy.py.out"
```

The same funding gives the same APR at any quoting interval, but APY grows slightly with more frequent compounding: 11.5719% hourly against 11.5714% per 8 hours. fundingkit makes you name the method, `annualize(rate, "simple")` or `annualize(rate, "compound")`, so an APR is never shown as an APY.

Funding changes every interval, so an annualized number is a rate, not a forecast. For a realized number over a history of different rates, use `annualize_history`; see [rates and intervals](../core.md).
