# hyperliquid funding

Official documentation checked 2026-12-11. [Funding mechanism](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding)

> Funding Rate (F) = Average Premium Index (P) + clamp (interest rate - Premium Index (P), -0.0005, 0.0005)

The ordinary perpetual uses five-second impact-price premiums averaged over an hour. The eight-hour formula uses 0.0001 interest and pays one eighth per hour. The current published hourly cap is 0.005. HIP-3 computes premium from the midpoint of the two impact prices relative to the oracle and allows deployer-configured interest and multipliers. The BTC history cassette checks the ordinary settlement layer only. [Deployer parameters](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/hip-3-deployer-actions)

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.

## Verification (2026-12-11)

- **Formula, interest, cadence, cap:** checked against the funding page: ±0.0005 clamp, 0.01% per 8h interest paid as one eighth per hour, five-second premium samples averaged over the hour, cap 0.5% per hour for every asset.
- **Recorded settlements:** 25 BTC `fundingHistory` rows reproduce the venue's rate from its recorded premium within 1e-10 (the venue rounds its published rate). HIP-3: `xyz:SP500` and `para:10Y` settlements reproduce with each dex's recorded multiplier, interest and clamp from `perpDexs`.
- **HIP-3 defaults:** the deployer page gives a default clamp of 0.0003, not the 0.0005 used by ordinary perps. Pass the dex's own settings (`Adjustment`); the default `Adjustment` is for ordinary perps only.
- **Not covered:** the page says the premium is "averaged" without naming the weighting. The predictor uses a simple mean; recorded hourly aggregates cannot distinguish weightings. Whether the 0.5%/h cap also binds HIP-3 dexes is not stated.
