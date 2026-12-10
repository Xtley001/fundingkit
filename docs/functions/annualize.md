# `annualize`

Annual rate of a `Rate`, as a decimal. The method is always explicit.

With `n = 365 days / interval` periods per year:

- **simple** (APR, what venues display): `r × n`
- **compound** (APY, reinvested every period): `(1 + r)ⁿ − 1`, evaluated as `expm1(n · log1p(r))` so small rates keep full precision.

| Rate | simple | compound |
|---|---|---|
| 0.0001 per 1h (HL, 1bp/h) | 0.876 | 1.40117… |
| 0.0001 per 8h (Binance) | 0.1095 | 0.11571… |
| −0.0001 per 1h | −0.876 | −0.58357… |

Compound needs `r > −1`: a loss of 100% or more in one period cannot be reinvested. Large compound results can overflow `f64` (1 per 1h compounds to 2⁸⁷⁶⁰): that is an `overflow` error, never `inf`.

## Examples

```rust
let apr = annualize(r, Method::Simple)?;   // 0.876 for 1bp/h
let apy = annualize(r, Method::Compound)?; // 1.4011…
```

```python
fk.annualize(fk.Rate(0.0001, "1h"), "simple")    # 0.876
fk.annualize(fk.Rate(0.0001, "1h"), "compound")  # 1.401170202551667
```

```js
annualize(new Rate(0.0001, "1h"), "simple") // 0.876
```

## Errors

`invalid_argument` unknown method, or compound with rate ≤ −1 · `overflow` result not representable

## Verified by

Golden cases [`fixtures/golden/annualize.json`](../../fixtures/golden/annualize.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
