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

Licensed under MIT OR Apache-2.0.
