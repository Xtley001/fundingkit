# binance funding

Official documentation checked 2026-12-11. [Funding mechanism](https://www.binance.com/en/support/faq/detail/360033525031)

> For symbols of which the funding interval is 1 hour, the average premium index is equally weighted.

For standard USDⓈ-M perpetuals, compute P from five-second samples. Weight samples 1 through n in chronological order except for the one-hour rule above. Add the interest adjustment bounded at ±0.0005, multiply by interval hours / 8, then bound by settlement limits. Use symbol-specific interest, interval and limits effective at settlement. A rolling venue indication can include samples from before the current interval. The predictor estimates the interval from its observed prefix. Special products can require session-specific premium adjustments.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.

## Verification (2026-12-11)

- **Formula:** checked against the FAQ (updated 2026-03-06): [P + clamp(I − P, ±0.05%)] / (8/N), five-second premium samples (12 per minute), weights 1..n for intervals above 1h and equal weights for 1h symbols, interest 0.01% per 8h for most symbols (0% for some, e.g. BNBUSDT, ETHBTC), limits applied after scaling (cap/floor ±0.75 × MMR for listed majors, ±2% otherwise, from `fundingInfo`).
- **Recorded settlements:** 21 settlements proven exactly with the envelope method on 8h and 4h symbols (every five-second sample lies between its minute candle's low and high, so the chronologically weighted lows and highs bound P; both bounds give the recorded rate). 4h symbols settle at 0.00005 = 0.0001 × 4/8, confirming the scaling and that interest is quoted per 8h. BNBUSDT confirms zero-interest symbols.
- **Window:** the FAQ's 09:00 example describes a rolling eight-hour window while its step 3 uses the funding period. The settlement cases here use the funding period (previous settlement to this one) and prove out under it; a rolling window was not tested.
- **Not covered:** 1h symbols (equal weights) and capped settlements. No 1h symbol was on the interest plateau when recorded, and minute candles are too wide to prove an off-plateau rate.

