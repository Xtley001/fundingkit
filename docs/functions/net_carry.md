# `net_carry`

Carry of holding a notional for a period at a constant funding rate, after a one-off cost.

For a short-perp position (or the short leg of a spread) earning `rate`:

- `gross = rate per hold × notional`
- `fees = cost × notional`
- `net = gross − fees`
- `apr = (rate per hold − cost) × 365d / hold` (simple, independent of notional)

$10,000 for 72h at 1bp/h with 0.23% round-trip cost: gross $72, fees $23, net $49, APR 59.6%. The hold is an interval (`"72h"`, `"30d"`), not a bare number of hours.

## Examples

```rust
let c = net_carry(rate, Interval::parse("72h")?, 0.0023, 10_000.0)?;
```

```python
fk.net_carry(fk.Rate(0.0001, "1h"), "72h", 0.0023, 10_000)
# Carry(gross=72.0, fees=23.0, net=49.0, apr=0.5961666666666667)
```

```js
netCarry(new Rate(0.0001, "1h"), "72h", 0.0023, 10000) // { gross: 72, fees: 23, net: 49, apr: 0.596… }
```

## Errors

`invalid_argument` NaN/∞ cost, negative or NaN/∞ notional · `invalid_interval` bad hold · `overflow`

## Verified by

Golden cases [`fixtures/golden/net_carry.json`](../../fixtures/golden/net_carry.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
