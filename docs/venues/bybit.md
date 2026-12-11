# bybit funding

Official documentation checked 2026-12-11. [Funding mechanism](https://announcements.bybit.com/en/article/update-to-funding-rate-calculation-formula-for-perpetual-contracts--art9f3b40f8766e/)

> Funding Rate = clamp([Average Premium Index + clamp(Interest Rate ? Average Premium Index, ?0.05%, 0.05%)] ? (N / 8), Funding Rate Lower Limit, Funding Rate Upper Limit)

The venue scheduled the final rollout batch for December 1, 2026. Apply this version only to periods governed by the revised rules. N is the effective settlement interval in hours. Weight minute premiums by chronological position. Interest is quoted per eight hours and the limits apply after scaling. Fetch effective symbol terms, especially when limits change during volatility. [Premium averaging](https://www.bybit.com/en/help-center/article/Introduction-to-Funding-Rate)

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.
