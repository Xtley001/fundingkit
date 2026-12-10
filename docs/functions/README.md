# fundingkit functions

All rates are decimal per interval and carry their interval. Positive funding means longs pay shorts. Costs are decimals of one leg's notional.

| Function | What it does |
|---|---|
| [`to_interval`](../../README.md) | Express a rate per another interval (linear) |
| [`normalize`](normalize.md) | Turn a quoted funding number into a `Rate`. |
| [`annualize`](annualize.md) | Annual rate of a `Rate`, as a decimal. The method is always explicit. |
| [`deannualize`](deannualize.md) | The per-interval `Rate` whose annual rate is `annual`; the inverse of `annualize`. |
| [`annualize_history`](annualize_history.md) | Realized annual rate of a history of consecutive funding rates. |
| [`round_trip_cost`](round_trip_cost.md) | Cost of opening and closing every leg once, as a decimal of one leg's notional. |
| [`walk_book`](walk_book.md) | Fill a quantity against one side of an order book: average price, worst price, slippage. |
| [`breakeven_hours`](breakeven_hours.md) | Hours of holding until funding pays back a cost. |
| [`net_carry`](net_carry.md) | Carry of holding a notional for a period at a constant funding rate, after a one-off cost. |
| [`spread`](spread.md) | Funding earned by a perp/perp trade: short one leg, long the other. |
