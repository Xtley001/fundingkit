---
description: Funding formulas, settlement intervals, caps and data endpoints of the five venues fundingkit implements.
---

# Venues

Each page states the venue's funding formula, settlement interval, clamps and caps as fundingkit implements them. It cites the venue's documentation and the date it was verified. `fundingkit.venues.<venue>.funding_rate(premium, terms)` computes a settlement from its premium; `predict_next(...)` estimates the next one from premium samples.

| Venue | Settlement | Page |
|---|---|---|
| Hyperliquid | hourly | [Hyperliquid](hyperliquid.md) |
| Binance | 8h by default; shorter on some symbols | [Binance](binance.md) |
| Bybit | 8h by default; per symbol `fundingIntervalHour` | [Bybit](bybit.md) |
| OKX | 8h by default; 1h, 2h or 4h on some instruments | [OKX](okx.md) |
| dYdX | hourly | [dYdX](dydx.md) |
