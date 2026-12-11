# hyperliquid funding

Official documentation checked 2026-12-11. [Funding mechanism](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding)

> Funding Rate (F) = Average Premium Index (P) + clamp (interest rate - Premium Index (P), -0.0005, 0.0005)

The ordinary perpetual uses five-second impact-price premiums averaged over an hour. The eight-hour formula uses 0.0001 interest and pays one eighth per hour. The current published hourly cap is 0.005. HIP-3 computes premium from the midpoint of the two impact prices relative to the oracle and allows deployer-configured interest and multipliers. The BTC history cassette checks the ordinary settlement layer only. The interaction between HIP-3 multipliers and caps still requires settlement evidence. [Deployer parameters](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/hip-3-deployer-actions)

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.
