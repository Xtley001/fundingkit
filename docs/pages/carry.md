---
description: Net carry of a funding trade after fees, hours to break even, and perp/perp funding spread.
---

# Carry and break-even

| Function | What it does |
|---|---|
| `net_carry(rate, hold, cost, notional)` | Funding earned over `hold` at a constant rate, minus a one-off `cost`. Returns `gross`, `fees`, `net` and the simple `apr`. |
| `breakeven_hours(rate, cost)` | Hours until funding pays back `cost`. `None`/`null` when the rate is zero or negative (never). `0` when there is no cost to recover. |
| `spread(short_leg, long_leg)` | Funding earned by shorting one perp and going long another, per hour. |

For a short perp earning `rate`:

- `gross = rate per hold × notional`
- `fees = cost × notional`
- `net = gross − fees`
- `apr = (rate per hold − cost) × 365 days / hold`

```python
--8<-- "docs/examples/python/carry.py"
```

Output:

```text
--8<-- "docs/examples/python/carry.py.out"
```

The hold is an interval (`"72h"`, `"30d"`), not a bare number of hours. These functions assume a constant rate; use [backtest](backtest.md) for realized histories.
