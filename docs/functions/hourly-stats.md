# Hourly carry statistics

Python exposes `fundingkit.stats`, and Node exposes `fundingkit/stats`. Provide contiguous realized hourly observations in chronological order. All rate arguments carry an interval. Annual and eight-hour rates raise an error. Convert the series to hourly observations before calling these functions.

* `ema(history, span)` seeds the average with the first observation, then gives each new rate weight 2 / (span + 1). The result carries the hourly interval.
* `persistence(history, threshold)` counts trailing hours at or above the threshold.
* `regime(current, previous)` takes two hourly market averages and returns label and trend. Above 0.0005 is HOT, above 0.0001 is NEUTRAL, and the rest is COLD. Changes inside the inclusive absolute band of 0.000005 per hour are stable, including at negative rates.
* `drawdown(equity)` gives the largest fractional loss from a running peak. Equity starts positive. An insolvent curve can exceed 100% drawdown.
* `sharpe(hourly_returns)` divides the mean hourly carry return by its sample standard deviation and multiplies by sqrt(8760), using zero risk-free carry. Fewer than two observations or zero dispersion gives no value.

The shared golden uses the first twelve BTC settlements in the 2026-12-11 Hyperliquid recording. Its equity example pays funding on a fixed 1,000 USD long. Its Sharpe example earns the same rates on a short.
