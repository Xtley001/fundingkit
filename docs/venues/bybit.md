# bybit funding

Official documentation checked 2026-12-11. [Funding mechanism](https://www.bybit.com/en/help-center/article/Introduction-to-Funding-Rate)

> Funding Rate (F) = clamp [(Average Premium Index (P) + clamp (Interest Rate (I) − Average Premium Index (P), 0.05%, -0.05%)) × (8/N), Funding Rate Upper Limit, Funding Rate Lower Limit]

N is the settlement interval in hours. The page's "× (8/N)" is applied by the venue as × N/8 (see Verification). Weight minute premiums by chronological position. Interest is quoted per eight hours and the limits apply after scaling. Normal limits are min((IMR − MMR) × 0.75, MMR); the venue may change the 0.75 factor (0.5–1) and switch a symbol to hourly settlement after a limit is hit, so fetch effective symbol terms.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.

## Verification (2026-12-11)

- **Formula:** checked against the help page (last updated 2026-11-24): ±0.05% clamp, eight-hour interest 0.01% (0% for some pairs such as USDCUSDT), minute premiums weighted 1..n, limits applied after scaling.
- **Scaling direction:** the help page writes the factor as × (8/N). Recorded settlements show the venue applies **N/8**: three 4h symbols on the interest plateau settled at exactly 0.00005 = 0.0001 × 4/8 (× 8/4 would give 0.0002). The implementation uses N/8.
- **Recorded settlements:** BTCUSDT 8h and three 4h symbols are proven exactly with the envelope method (every minute sample lies between its candle's low and high; the formula is monotone in the premium, so equal outputs at both envelopes prove the rate).
- **Not covered:** a settlement off the interest plateau and a capped settlement. Minute candles are too wide to prove those.
