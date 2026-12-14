---
description: Attribute a hedged position's P&L to funding, fees, basis, price and slippage; equity curves, Sharpe, CAGR and max drawdown.
---

# P&L attribution

`pnl.attribute(position)` splits a hedged position's P&L into `funding`, `fees`, `basis`, `pricePerp`, `priceHedge` and `slippage`. `total` is their sum, taken in that order, so the parts add up to it exactly.

A position is `{"perp": leg, "hedge": leg, "funding", "fees"}`. A leg is `{"quantity"}` (signed, positive = long), `"entryPrice"` and `"exitPrice"`, with optional `"entryReference"`/`"exitReference"` (the mark or mid at the decision; the default is the fill). `funding` is received (+) or paid (−). `fees` is paid (+) or a net rebate (−); in the result, fees paid are negative.

| Function | What it does |
|---|---|
| `attribute_ledger(ledger)` | Attribution of every position in a [backtest](backtest.md) ledger. |
| `equity_curve(initial, start, flows)` | Equity after each cash flow. |
| `metrics(curve, periods_per_year)` | Sharpe, CAGR and max drawdown together. |
| `sharpe`, `cagr`, `max_drawdown` | Each metric alone. |

Conventions:

- **Sharpe:** point-to-point simple returns, zero risk-free rate, sample standard deviation (n − 1), annualized by √periods_per_year.
- **CAGR:** ACT/365, `(last / first) ** (1 / years) − 1`.
- **Max drawdown:** the largest fall from the running peak, as a fraction of that peak.

```python
--8<-- "docs/examples/python/pnl.py"
```

Output:

```text
--8<-- "docs/examples/python/pnl.py.out"
```
