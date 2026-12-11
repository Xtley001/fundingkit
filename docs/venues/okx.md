# okx funding

Official documentation checked 2026-12-11. [Funding mechanism](https://www.okx.com/en-sg/help/perps-funding-fee-mechanism)

> ( Average premium index + clamp ( Interest rate − Average premium index, 0.05%, −0.05% ) ) / ( 8 / N )

Weight successive minute premiums by 1 through n. Add the adjustment bounded at ±0.0005 using eight-hour interest (normally 0.0001). Divide by 8/N, then limit the result to the settlement floor and cap. N is the effective interval in hours (1, 2, 4 or 8). The preceding minute's calculation applies at assessment. Historical data spanning a rule change needs the formula and limits effective at the time.

Rates and premiums are decimal fractions. Positive funding means longs pay shorts. Caps and floors are fractions per explicit settlement interval. A prediction uses only observations available by the requested time.

## Verification (2026-12-11)

- **Formula:** checked against the help page: clamp(P + clamp(I − P, ±0.05%)) / (8/N), interest fixed at 0.01% for every interval, N ∈ {1, 2, 4, 8}, minute premiums weighted 1..n over the last settlement interval.
- **Recorded settlements:** one BTC-USDT-SWAP 8h settlement is reproduced from its complete 480-minute premium history to 1e-15, off the plateau (0.0000224…). This exercises the weighting, the clamp and the scaling together.
- **Not covered:** 1h/2h/4h symbols and capped settlements have no recorded case yet.
