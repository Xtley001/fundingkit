# binance funding

Official documentation checked 2026-12-11. [Funding mechanism](https://www.binance.com/en/support/faq/detail/360033525031)

> For symbols of which the funding interval is 1 hour, the average premium index is equally weighted.

For standard USDⓈ-M perpetuals, compute P from five-second samples. Weight samples 1 through n in chronological order except for the one-hour rule above. Add the interest adjustment bounded at ±0.0005, multiply by interval hours / 8, then bound by settlement limits. Use symbol-specific interest, interval and limits effective at settlement. A rolling venue indication can include samples from before the current interval. The predictor estimates the interval from its observed prefix. The hourly OHLC cassette lacks the five-second series for the recorded settlements. Special products can require session-specific premium adjustments.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.
