# dydx funding

Official documentation checked 2026-12-11. [Funding mechanism](https://help.dydx.trade/en/articles/166992-default-funding-rates-on-dydx)

> Funding Rate = (Premium Component / 8) + Interest Rate Component

Use the arithmetic mean of the funding-sample epochs in an hour. Each input is the chain-accepted premium sample after vote aggregation. Interest here is hourly. The documented default eight-hour cap is six times the initial-minus-maintenance margin fraction. Governance can change sample clamps, epoch lengths and tier parameters. Indexer historicalFunding provides the realized rate and oracle price. It omits the votes and the accepted sample sequence. Chain integer rounding and missing-vote handling require chain data.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.

## Verification (2026-12-11)

- **Formula:** checked against the help article (dated 2026-04-23): rate = premium/8 + interest, interest 0% by default, one sample per minute (median of block votes), hourly simple average of the 60 samples, hourly payment. The 8-hour cap is 600% × (IMF − MMF); pass it per hour (÷ 8) as `cap`/`floor`.
- **Recorded settlements:** one BTC-USD settlement is reproduced exactly from the 60 premium samples read from chain state at the block before settlement, with governance terms (clamp factor, liquidity tier) read at the same height.
- **Integer aggregation:** samples are integer ppm and the mean truncates toward zero (chain `AvgInt32`); the help article does not describe this, the recorded settlement confirms it.
- **Ambiguity in the article:** it also says the rate is "simply the one-hour premium" for markets without interest, which conflicts with its own /8 formula. The recorded settlement matches premium/8.
