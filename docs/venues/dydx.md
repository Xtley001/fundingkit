# dydx funding

Official documentation checked 2026-12-11. [Funding mechanism](https://help.dydx.trade/en/articles/166992-default-funding-rates-on-dydx)

> Funding Rate = (Premium Component / 8) + Interest Rate Component

Use the arithmetic mean of the funding-sample epochs in an hour. Each input is the chain-accepted premium sample after vote aggregation. Interest here is hourly. The documented default eight-hour cap is six times the initial-minus-maintenance margin fraction. Governance can change sample clamps, epoch lengths and tier parameters. Indexer historicalFunding provides the realized rate and oracle price. It omits the votes and the accepted sample sequence. Chain integer rounding and missing-vote handling require chain data.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.
