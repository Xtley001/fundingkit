# `round_trip_cost`

Cost of opening and closing every leg once, as a decimal of one leg's notional.

`2 × Σ (f × makerᵢ + (1 − f) × takerᵢ) / 10,000`, where fees are in **bps per side** (negative maker = rebate) and `f` is the share of volume filled as maker (0 = all taker, 1 = all maker).

| Trade | Legs |
|---|---|
| Cash-and-carry (short perp, long spot) | `[perp fees, spot fees]` |
| Cross-venue perp/perp | `[perp A fees, perp B fees]` |

Example: perp 1.5/4.5 bps, spot 4/7 bps, all taker: `2 × (4.5 + 7) / 10,000 = 0.0023` (0.23%). Pass this to `breakeven_hours` or `net_carry`. Tier tables per venue come with the venue modules (L3).

## Examples

```rust
let cost = round_trip_cost(&[perp, spot], 0.0)?; // 0.0023
```

```python
fk.round_trip_cost([fk.Fees(1.5, 4.5), fk.Fees(4, 7)], 0.0)  # 0.0023
```

```js
roundTripCost([{ maker: 1.5, taker: 4.5 }, { maker: 4, taker: 7 }], 0) // 0.0023
```

## Errors

`invalid_argument` no legs, NaN/∞ fee, maker fraction outside 0..=1

## Verified by

Golden cases [`fixtures/golden/round_trip_cost.json`](../../fixtures/golden/round_trip_cost.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
