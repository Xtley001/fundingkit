# `spread`

Funding earned by a perp/perp trade: short one leg, long the other.

`short − long`, both expressed per the **shorter** of the two intervals.

Short Binance BTC at 0.01%/8h and long Hyperliquid BTC at −0.005%/h: per 1h, `0.0000125 − (−0.00005) = 0.0000625`. Pass the result to `annualize`, `breakeven_hours` or `net_carry`.

Venues that settle on different schedules make this an average earning rate, not a per-settlement payment. `spread(a, b) = −spread(b, a)` exactly (property-tested). Cash-and-carry needs no spread: a short perp earns its own rate.

## Examples

```rust
let s = spread(binance_8h, hl_1h)?; // per 1h
```

```python
fk.spread(fk.Rate(0.0001, "8h"), fk.Rate(-0.00005, "1h"))  # Rate(6.25e-5, "1h")
```

```js
spread(new Rate(0.0001, "8h"), new Rate(-0.00005, "1h"))
```

## Errors

`overflow` difference not representable

## Verified by

Golden cases [`fixtures/golden/spread.json`](../../fixtures/golden/spread.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
