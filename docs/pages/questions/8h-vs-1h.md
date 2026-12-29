---
description: Compare an 8-hour funding rate with a 1-hour funding rate across exchanges without the 8x unit mistake.
faq:
  - q: How do I compare 8-hour and 1-hour funding rates?
    a: Convert both to the same interval before comparing. 0.0100% per 8 hours is 0.001250% per hour, so it pays less than 0.0015% per hour (0.0120% per 8 hours). As APR they are 10.95% and 13.14%.
---

# How do I compare 8h and 1h funding rates?

Binance, Bybit and OKX display funding per 8 hours on most symbols. Hyperliquid and dYdX display it per hour. Comparing the displayed numbers directly is off by a factor of 8.

Bring both to one interval, either per hour, per 8 hours or annualized, and then compare:

```python
--8<-- "docs/examples/python/q_8h_vs_1h.py"
```

Output:

```text
--8<-- "docs/examples/python/q_8h_vs_1h.py.out"
```

0.0015% per hour looks smaller than 0.0100% but pays more: 0.0120% per 8 hours. A trade that shorts the higher-paying perp and longs the other earns the difference, 0.000250% per hour, before fees.

fundingkit makes this mistake hard: a `Rate` always carries its interval, `normalize` takes the venue's displayed number together with its unit and interval, and `spread` converts both legs before subtracting. The data adapters return `intervalMs` with every row, including on symbols whose interval changed; see [venue adapters](../data/adapters.md).
