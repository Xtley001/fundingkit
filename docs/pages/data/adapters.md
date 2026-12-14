---
description: Read current funding rates, settled history and live streams from Hyperliquid, Binance, Bybit, OKX and dYdX as unit-safe records.
---

# Venue adapters

`fundingkit.data` (Python, extra `data`) and `fundingkit-data` (npm) read public funding data from five venues and return records of one schema: `venue`, `symbol`, `base`, `quote`, `rate`, `intervalMs`, `timestamp`, `predicted`, plus `markPrice`, `indexPrice`, `premium` and `nextFundingTime` when the venue sends them. `rate` is a decimal per `intervalMs`, so `Rate(rate, intervalMs)` is always correct.

Each adapter has three calls:

| Call | Returns |
|---|---|
| `current_rates(symbol=None)` / `currentRates(symbol?)` | The predicted rate for the next settlement, for one symbol or every active perp. |
| `history(symbol, start, end)` | Settled rates in `[start, end)`, UTC epoch milliseconds, oldest first, without duplicates. |
| `stream(symbol)` | An async iterator of predicted-rate records from the venue's WebSocket. |

No API key is needed. Pass `request=` to supply your own transport, for example a cache, a proxy or a recording as below.

```python
--8<-- "docs/examples/python/data.py"
```

Output:

```text
--8<-- "docs/examples/python/data.py.out"
```

```js
--8<-- "docs/examples/ts/data.mjs"
```

Output:

```text
--8<-- "docs/examples/ts/data.mjs.out"
```

## History paging

Venues cap rows per request, so `history` pages until the window is covered:

| Venue | Endpoint | Page | Cursor |
|---|---|---|---|
| Hyperliquid | `POST /info` `fundingHistory` | 48 hours per request | forward from `start` |
| Binance | `/fapi/v1/fundingRate` (USDⓈ-M), `/dapi/v1/fundingRate` (COIN-M, symbols ending `_PERP`) | 100 rows | backward by `endTime` |
| Bybit | `/v5/market/funding/history` (`linear` or `inverse`) | 200 rows | backward by `endTime` |
| OKX | `/api/v5/public/funding-rate-history` | 100 rows | backward by `after` |
| dYdX | `/v4/historicalFunding/{ticker}` | 100 rows | backward by `effectiveBeforeOrAt` |

Settlement payloads on Binance, Bybit and OKX carry no interval. The adapter infers each row's interval from the spacing to the previous settlement, rounded to the minute, so a symbol that moved from 8h to 4h settlements is read correctly on both sides of the change. A venue's first-ever settlement takes the spacing to the next one. OKX history uses `realizedRate`, the rate actually paid.

## Streams and keepalives

| Venue | Channel | Keepalive |
|---|---|---|
| Hyperliquid | `activeAssetCtx` | `{"method":"ping"}` every 50 s |
| Binance | `<symbol>@markPrice@1s` | protocol-level ping, answered by the client |
| Bybit | `tickers.<symbol>` (`stream.bybit.com`, falling back to `stream.bytick.com`) | `{"op":"ping"}` every 20 s |
| OKX | `funding-rate` | text `ping` every 25 s (OKX closes idle sockets after 30 s) |
| dYdX | `v4_markets` | protocol-level ping, answered by the client |

Streams reconnect after a dropped socket, with backoff from 1 s doubling to 30 s. Venue error frames are raised, not retried. The keepalive table is exported as `KEEPALIVE`.

REST calls retry up to four times with backoff, rotating hosts where a venue has more than one (Bybit: `api.bybit.com`, `api.bytick.com`).
