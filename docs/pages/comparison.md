---
description: fundingkit compared with ccxt, Hummingbot and writing your own funding-rate code, by what each one does and does not do.
---

# fundingkit, ccxt, Hummingbot or DIY

These tools solve different problems and are often used together. This table states what each does, as of December 2026.

| | fundingkit | ccxt | Hummingbot | Your own code |
|---|---|---|---|---|
| What it is | Funding and carry math library, plus read-only venue data adapters | Unified exchange API client for 100+ exchanges | Trading bot framework with exchange connectors and strategies | Whatever you write |
| Reads funding rates | 5 venues natively; others through the ccxt bridge | Yes: `fetchFundingRate`, `fetchFundingRateHistory` on supported exchanges | Through its connectors | You implement each venue's API |
| Rate carries its interval | Always: every value is a `Rate` with an interval; history rows carry `intervalMs` | `interval` field where the exchange reports one | Depends on the connector | Up to you |
| Venue settlement formulas (premium → rate, prediction) | 5 venues, reproduced against recorded settlements | No | No | You implement and verify them |
| Fees, break-even, net carry, margin, backtest, P&L attribution | Yes | No | Inside its strategies | You implement them |
| Places orders | No | Yes | Yes | Up to you |
| Languages | Rust, Python, Node, WebAssembly, with bit-identical results | JavaScript, Python, PHP, C#, Go | Python | Any |
| License | MIT OR Apache-2.0 | MIT | Apache-2.0 | Yours |

**When to use which**

- **fundingkit** when you need funding numbers you can trust across venues and intervals: comparing rates, costing a trade, sizing margin, backtesting a carry strategy. Use it beside an execution layer.
- **ccxt** when you need to trade or read market data on many exchanges through one API. `fundingkit.data.from_ccxt` turns its funding responses into interval-safe records.
- **Hummingbot** when you want a complete bot with order management and ready-made strategies, and are willing to adopt its framework.
- **Your own code** when you trade one venue with one formula and can test it yourself. The common bug is mixing per-8h and per-1h rates; see [8h vs 1h](questions/8h-vs-1h.md).

Corrections are welcome as issues or pull requests in the [repository](https://github.com/Xtley001/fundingkit).
