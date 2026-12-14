---
description: Cash-and-carry funding trade versus cross-exchange perp/perp funding arbitrage, compared on rate, fees and break-even.
faq:
  - q: What is the difference between cash-and-carry and cross-exchange funding arbitrage?
    a: Cash-and-carry shorts a perpetual and holds the same coin spot, earning that perp's full funding. Cross-exchange shorts the higher-funding perp on one venue and longs a perp on another, earning only the difference between the two rates, but it needs no spot and both legs use margin.
---

# Cash-and-carry or cross-exchange funding arbitrage?

Both trades are delta-neutral and both earn funding. They differ in what they earn and what they risk.

| | Cash-and-carry | Cross-exchange (perp/perp) |
|---|---|---|
| Legs | short perp, long spot | short perp on venue A, long perp on venue B |
| Earns | the perp's funding rate | the spread between the two rates |
| Capital | spot fully paid, plus perp margin | margin on both venues |
| Main risks | perp liquidation while the spot gain sits in another account; spot depeg | either leg liquidated; the spread flips; settlement times differ between venues |

```python
--8<-- "docs/examples/python/q_carry_vs_cross.py"
```

Output:

```text
--8<-- "docs/examples/python/q_carry_vs_cross.py.out"
```

In this example the cash-and-carry earns the full 0.003000% per hour and nets $27.40 over 7 days. The cross-exchange trade earns only the spread, 0.001750% per hour, and nets $10.40 despite lower fees. Cross-exchange wins when the two venues' rates diverge by more than one venue's rate. That happens when one perp is crowded long and the other short.

A cross-exchange trade must convert both rates to one interval before subtracting; see [8h vs 1h](8h-vs-1h.md). For the liquidation risk of the short leg, see [liquidation price of a hedged short](liquidation-hedged-short.md).
