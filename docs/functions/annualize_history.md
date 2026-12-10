# `annualize_history`

Realized annual rate of a history of consecutive funding rates.

Each rate is paid once over its own interval; intervals may differ (a venue that moved a symbol from 8h to 1h funding):

- **simple:** `Σ rᵢ × 365d / Σ intervalᵢ`
- **compound:** `Π (1 + rᵢ)^(365d / Σ intervalᵢ) − 1`

Sums use compensated (Neumaier) summation, so long histories of tiny rates don't drift. A history of `k` copies of one rate equals `annualize` of that rate, and order does not matter (both property-tested).

## Examples

```rust
let apr = annualize_history(&history, Method::Simple)?;
```

```python
fk.annualize_history([fk.Rate(0.0001, "1h")] * 3 + [fk.Rate(0.0008, "8h")], "simple")  # 0.8760000000000001 (0.876 to 1 ulp)
```

```js
annualizeHistory([new Rate(0.0001, "1h"), { value: 0.0008, interval: "8h" }], "simple")
```

## Errors

`invalid_argument` empty history, unknown method, or compound with any rate ≤ −1

## Verified by

Golden cases [`fixtures/golden/annualize_history.json`](../../fixtures/golden/annualize_history.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
