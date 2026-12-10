# `normalize`

Turn a quoted funding number into a `Rate`.

| Unit | Means | `normalize(x, unit, "1h")` |
|---|---|---|
| `decimal` | `0.0001` = 0.01% | `x` |
| `percent` | `0.01` = 0.01% | `x / 100` |
| `bps` | `1` = 0.01% | `x / 10,000` |

The interval is **required**: a bare number cannot be a rate, because 0.01% per hour and 0.01% per 8 hours differ by 8x. Binance's UI shows `0.0100%` per 8h: `normalize(0.01, "percent", "8h")`. Hyperliquid's API returns a decimal per hour: `normalize(x, "decimal", "1h")`.

**Sign convention (all of fundingkit):** a positive rate means longs pay shorts.

## Examples

```rust
let r = normalize(0.01, RateUnit::Percent, Interval::EIGHT_HOURS)?; // Rate(0.0001, 8h)
```

```python
fk.normalize(0.01, "percent", "8h")  # Rate(0.0001, "8h")
```

```js
normalize(0.01, "percent", "8h") // Rate(0.0001, "8h")
```

## Errors

`invalid_argument` unknown unit · `invalid_interval` bad interval · `non_finite_rate` NaN/∞ value

## Verified by

Golden cases [`fixtures/golden/normalize.json`](../../fixtures/golden/normalize.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
