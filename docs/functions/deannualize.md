# `deannualize`

The per-interval `Rate` whose annual rate is `annual`; the inverse of `annualize`.

- **simple:** `a × interval / 365d`
- **compound:** `(1 + a)^(interval / 365d) − 1`, as `expm1(log1p(a) / n)`

`deannualize(annualize(r, m), m, r.interval) ≈ r` to 1e-12 for every realistic rate (property-tested). Near an annual loss of 100% the inverse is ill-conditioned: `1 + a` keeps few significant digits.

## Examples

```rust
let hourly = deannualize(0.876, Method::Simple, Interval::HOUR)?; // Rate(0.0001, 1h)
```

```python
fk.deannualize(0.1, "compound", "1d")  # daily rate that compounds to 10%/yr
```

```js
deannualize(0.876, "simple", "1h") // Rate(0.0001, "1h")
```

## Errors

`invalid_argument` NaN/∞ annual, unknown method, or compound with annual ≤ −1 · `invalid_interval` bad interval

## Verified by

Golden cases [`fixtures/golden/deannualize.json`](../../fixtures/golden/deannualize.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
