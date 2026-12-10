# `walk_book`

Fill a quantity against one side of an order book: average price, worst price, slippage.

`levels` are `[price, size]`, best first: asks ascending to **buy**, bids descending to **sell**. Prices must be strictly worse at each level, and every price and size > 0.

- `avgPrice = Σ priceᵢ × takenᵢ / qty`
- `worstPrice` = last level touched (a limit price for an IOC of the same size)
- `slippage = (avg − best) / best` buying, `(best − avg) / best` selling; always ≥ 0

Bigger orders never fill at a better average (property-tested). If the book holds less than `qty` the result is `insufficient_liquidity`, never a partial answer.

## Examples

```rust
let f = walk_book(&asks, Side::Buy, 2.0)?; // avg 100.5, worst 101, slippage 0.005
```

```python
fk.walk_book([(100, 1), (101, 2), (103, 5)], "buy", 2)  # Fill(avg_price=100.5, worst_price=101.0, slippage=0.005)
```

```js
walkBook([[100, 1], [101, 2], [103, 5]], "buy", 2) // { avgPrice: 100.5, worstPrice: 101, slippage: 0.005 }
```

## Errors

`invalid_argument` bad side, qty ≤ 0, empty book, bad or unsorted level · `insufficient_liquidity` book too shallow

## Verified by

Golden cases [`fixtures/golden/walk_book.json`](../../fixtures/golden/walk_book.json) (hand-derived), run in Rust, Python, Node and WASM; exact `Fraction`/`Decimal` oracle (`oracle/fundingkit_oracle/core_math.py`) on thousands of random inputs; property tests in `crates/fundingkit-core/tests/properties_core_math.rs`; bit-identical results across all four runtimes (`tools/parity/run.py`).
