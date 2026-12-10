# `breakeven_hours`

Hours of holding until funding pays back a cost.

`hours = cost / (rate per 1h)`, with `cost` a decimal of notional (e.g. from `round_trip_cost`).

- `cost ≤ 0` → `0` (already paid back)
- rate ≤ 0 → `null` / `None`: it never pays back
- more hours than an `f64` holds → `null`

The division happens in the rate's own interval and is scaled afterwards, so a tiny rate never underflows to a false "never". Monotone: more cost never breaks even sooner, a higher rate never later (property-tested).

## Examples

```rust
let h = breakeven_hours(rate, 0.0023)?; // Some(23.0) at 1bp/h
```

```python
fk.breakeven_hours(fk.Rate(0.0001, "1h"), 0.0023)  # 23.0
fk.breakeven_hours(fk.Rate(0.0001, "8h"), 0.0023)  # 184.0
```

```js
breakevenHours(new Rate(0.0001, "1h"), 0.0023) // 23
```

## Errors

`invalid_argument` NaN/∞ cost

## Verified by

Golden cases [`fixtures/golden/breakeven_hours.json`](../../fixtures/golden/breakeven_hours.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
