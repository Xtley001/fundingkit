---
description: Exponential moving average, persistence, regime, Sharpe ratio and drawdown of hourly funding histories.
---

# Statistics

All functions take contiguous hourly observations, oldest first. A rate with any other interval is refused; convert it with [`to_interval`](core.md) first.

| Function | What it does |
|---|---|
| `ema(history, span)` | Exponential moving average with `alpha = 2 / (span + 1)`, as an hourly `Rate`. |
| `persistence(history, threshold)` | Number of trailing hours at or above `threshold`. |
| `regime(current, previous)` | `[level, trend]` of a market-average hourly rate. Level: `HOT` above 0.05%/h, `NEUTRAL` above 0.01%/h, else `COLD`. Trend: `rising` or `falling` when the change exceeds 0.0005%/h, else `stable`. |
| `sharpe(history)` | Mean over sample standard deviation of the hourly rates, annualized by √8760. `None` if undefined. |
| `drawdown(equity)` | Largest fall from a running peak, as a fraction of that peak. |

```python
--8<-- "docs/examples/python/stats.py"
```

Output:

```text
--8<-- "docs/examples/python/stats.py.out"
```
