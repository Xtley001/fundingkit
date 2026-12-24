---
description: Rate, Interval, normalize, to_interval and annualize. How fundingkit keeps funding rates unit-safe across venues.
---

# Rates and intervals

A **`Rate`** is a decimal paid per **interval**. `Rate(0.0001, "8h")` means 0.01% of notional every 8 hours. Positive funding means longs pay shorts.

An **interval** is a string such as `"30m"`, `"1h"`, `"8h"` or `"1d"`, or a whole number of milliseconds. Zero, negative and fractional milliseconds are refused.

| Function | What it does |
|---|---|
| `normalize(value, unit, interval)` | A venue's quoted number (`"decimal"`, `"percent"` or `"bps"`) at its interval, as a `Rate`. |
| `to_interval(rate, interval)` | The same rate per another interval. Linear: per-8h × 1/8 = per-1h. |
| `annualize(rate, method)` | Annual rate as a decimal. `"simple"` (APR) scales linearly; `"compound"` (APY) reinvests every interval. The method has no default. |
| `deannualize(annual, method, interval)` | The inverse of `annualize`. |
| `annualize_history(rates, method)` | Realized annual rate of consecutive settlements, each with its own interval. |

A year is 365 days (8,760 hours) in both methods.

```python
--8<-- "docs/examples/python/core.py"
```

Output:

```text
--8<-- "docs/examples/python/core.py.out"
```

## Why intervals are part of the value

Binance, Bybit and OKX settle most perps every 8 hours, but some symbols every 4, 2 or 1 hours. Hyperliquid and dYdX settle hourly. A bare number such as `0.0001` is ambiguous by a factor of 8. In fundingkit the number never travels without its interval, and any comparison first brings both sides to one interval.

## Errors

Every runtime uses the same error codes: `invalid_argument` (NaN, infinity, out of range), `invalid_interval`, `overflow`. Python raises `FundingkitError`, Node throws an `Error` whose message starts with the code, and Rust returns `fundingkit::Error`.
