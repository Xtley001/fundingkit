# fundingkit

Open-source, deterministic funding-rate math for perpetual futures. A rate carries its interval. A decimal value of 0.0001 per hour means 0.01% per hour. Conversion scales linearly by target milliseconds divided by source milliseconds. The Rust core performs no I/O.

```rust
use fundingkit::{Interval, Rate, to_interval};
fn main() -> Result<(), fundingkit::Error> {
    let hourly = Rate::new(0.0001, Interval::HOUR)?;
    let eight_hours = to_interval(hourly, Interval::EIGHT_HOURS)?;
    assert_eq!(eight_hours.value(), 0.0008);
    Ok(())
}
```

```python
from fundingkit import Rate, to_interval
assert to_interval(Rate(0.0001, "1h"), "8h").value == 0.0008
```

```js
const { Rate, toInterval } = require("fundingkit");
const eightHours = toInterval(new Rate(0.0001, "1h"), "8h");
console.log(eightHours.value); // 0.0008
```

The WASM Node.js build exposes the same JavaScript API from `bindings/wasm/pkg`. Numeric intervals are whole milliseconds from 1 through 2^53 − 1. Strings accept unsigned digits followed by ms, s, m, h, d or w.

## Core math

Positive funding means longs pay shorts. Costs are decimals of one leg's notional. One page per function in [`docs/functions`](docs/functions/README.md).

| Function | What it does |
|---|---|
| `normalize` | quoted number (decimal / percent / bps) + interval → `Rate` |
| `to_interval` | express a rate per another interval |
| `annualize` / `deannualize` | APR (`simple`) or APY (`compound`), both directions |
| `annualize_history` | realized annual rate of a funding history |
| `round_trip_cost` | maker/taker-mixed cost of opening and closing every leg |
| `walk_book` | average price, worst price and slippage from an order book |
| `breakeven_hours` | hours until funding pays back a cost |
| `net_carry` | gross, fees, net and APR of holding a position |
| `spread` | perp/perp funding spread (short leg − long leg) |

```python
import fundingkit as fk
rate = fk.Rate(0.0001, "1h")                                     # 1bp per hour
cost = fk.round_trip_cost([fk.Fees(1.5, 4.5), fk.Fees(4, 7)], 0)  # 0.0023
fk.breakeven_hours(rate, cost)                                   # 23.0
fk.net_carry(rate, "72h", cost, 10_000).net                      # 49.0
```

Every function returns bit-identical results in Rust, Python, Node and WASM, and is checked against an exact `Fraction`/`Decimal` oracle.

Licensed under MIT OR Apache-2.0.
