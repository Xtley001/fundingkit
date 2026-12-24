//! Node bindings (napi-rs): the `fundingkit` npm package.

use napi::bindgen_prelude::*;
use napi_derive::napi;

fn err(e: &fundingkit::Error) -> Error {
    Error::new(Status::InvalidArg, e.to_string())
}

fn interval(v: Either3<String, f64, Unknown<'_>>) -> Result<fundingkit::Interval> {
    match v {
        Either3::A(s) => fundingkit::Interval::parse(&s),
        Either3::B(ms) => fundingkit::Interval::from_ms_f64(ms),
        Either3::C(_) => Err(fundingkit::Error::new(
            fundingkit::ErrorCode::InvalidInterval,
            "expected an interval string or whole milliseconds",
        )),
    }
    .map_err(|e| err(&e))
}

/// A funding rate: decimal fraction per interval (`new Rate(0.0001, "1h")` = 0.01% per hour).
#[napi]
#[derive(Clone, Copy)]
pub struct Rate(fundingkit::Rate);

#[napi]
impl Rate {
    /// `interval` is a string like `"8h"` or a whole number of milliseconds.
    #[napi(constructor)]
    pub fn new(
        value: f64,
        #[napi(ts_arg_type = "string | number")] interval_: Either3<String, f64, Unknown<'_>>,
    ) -> Result<Self> {
        fundingkit::Rate::new(value, interval(interval_)?)
            .map(Rate)
            .map_err(|e| err(&e))
    }

    /// Decimal rate per `intervalMs`.
    #[napi(getter)]
    pub fn value(&self) -> f64 {
        self.0.value()
    }

    /// The interval the rate applies to, in milliseconds.
    #[napi(getter)]
    #[allow(clippy::cast_precision_loss)] // intervals are <= 2^53 - 1
    pub fn interval_ms(&self) -> f64 {
        self.0.interval().as_ms() as f64
    }

    /// The interval as a short string, e.g. "8h".
    #[napi(getter)]
    pub fn interval(&self) -> String {
        self.0.interval().to_string()
    }

    #[napi(js_name = "toString")]
    pub fn describe(&self) -> String {
        format!("Rate({:?}, \"{}\")", self.0.value(), self.0.interval())
    }
}

/// Express `rate` per a different interval by linear scaling: 0.0001 per 1h → 0.0008 per 8h.
#[napi]
pub fn to_interval(
    rate: &Rate,
    #[napi(ts_arg_type = "string | number")] interval_: Either3<String, f64, Unknown<'_>>,
) -> Result<Rate> {
    fundingkit::to_interval(rate.0, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

fn method(s: &str) -> Result<fundingkit::Method> {
    fundingkit::Method::parse(s).map_err(|e| err(&e))
}

/// Turn a quoted number into a Rate: `normalize(0.01, "percent", "1h")` is `Rate(0.0001, "1h")`.
#[napi]
pub fn normalize(
    value: f64,
    #[napi(ts_arg_type = "'decimal' | 'percent' | 'bps'")] unit: String,
    #[napi(ts_arg_type = "string | number")] interval_: Either3<String, f64, Unknown<'_>>,
) -> Result<Rate> {
    let unit = fundingkit::RateUnit::parse(&unit).map_err(|e| err(&e))?;
    fundingkit::normalize(value, unit, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

/// Annual rate of `rate` as a decimal: "simple" (APR) or "compound" (APY), 365-day year.
#[napi]
pub fn annualize(
    rate: &Rate,
    #[napi(ts_arg_type = "'simple' | 'compound'")] method_: String,
) -> Result<f64> {
    fundingkit::annualize(rate.0, method(&method_)?).map_err(|e| err(&e))
}

/// The per-`interval` Rate whose annual rate is `annual`.
#[napi]
pub fn deannualize(
    annual: f64,
    #[napi(ts_arg_type = "'simple' | 'compound'")] method_: String,
    #[napi(ts_arg_type = "string | number")] interval_: Either3<String, f64, Unknown<'_>>,
) -> Result<Rate> {
    let m = method(&method_)?;
    fundingkit::deannualize(annual, m, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

/// A rate as data: a `Rate` instance or a plain `{ value, interval }` object.
#[napi(object)]
pub struct RateLike {
    pub value: f64,
    pub interval: Either<String, f64>,
}

/// Realized annual rate of consecutive rates, each paid once over its own interval.
#[napi]
pub fn annualize_history(
    rates: Vec<RateLike>,
    #[napi(ts_arg_type = "'simple' | 'compound'")] method_: String,
) -> Result<f64> {
    let core = read_rates(rates)?;
    fundingkit::annualize_history(&core, method(&method_)?).map_err(|e| err(&e))
}

/// One market's fees per side traded, in basis points (negative = rebate).
#[napi(object)]
pub struct FeeLeg {
    pub maker: f64,
    pub taker: f64,
}

/// Cost of opening and closing every leg once, as a decimal of one leg's notional.
#[napi]
pub fn round_trip_cost(legs: Vec<FeeLeg>, maker_fraction: f64) -> Result<f64> {
    let mut core = Vec::with_capacity(legs.len());
    for l in legs {
        let bps = |v| fundingkit::Bps::new(v).map_err(|e| err(&e));
        core.push(fundingkit::Fees::new(bps(l.maker)?, bps(l.taker)?));
    }
    fundingkit::round_trip_cost(&core, maker_fraction).map_err(|e| err(&e))
}

/// Result of walking an order book.
#[napi(object)]
pub struct Fill {
    /// Volume-weighted average fill price.
    pub avg_price: f64,
    /// Price of the last level touched.
    pub worst_price: f64,
    /// How much worse than the best price the average is, as a decimal (>= 0).
    pub slippage: f64,
}

/// Fill `qty` against one side of a book: `levels` is `[[price, size], ...]`, best first.
#[napi]
pub fn walk_book(
    #[napi(ts_arg_type = "Array<[number, number]>")] levels: Vec<Vec<f64>>,
    #[napi(ts_arg_type = "'buy' | 'sell'")] side: String,
    qty: f64,
) -> Result<Fill> {
    let side = fundingkit::Side::parse(&side).map_err(|e| err(&e))?;
    let mut book = Vec::with_capacity(levels.len());
    for l in levels {
        let [price, size] = l[..] else {
            return Err(err(&fundingkit::Error::new(
                fundingkit::ErrorCode::InvalidArgument,
                "each level must be [price, size]",
            )));
        };
        book.push(fundingkit::BookLevel { price, size });
    }
    let f = fundingkit::walk_book(&book, side, qty).map_err(|e| err(&e))?;
    Ok(Fill {
        avg_price: f.avg_price,
        worst_price: f.worst_price,
        slippage: f.slippage,
    })
}

/// Hours until funding at `rate` pays back `cost` (decimal of notional); null if never.
#[napi]
pub fn breakeven_hours(rate: &Rate, cost: f64) -> Result<Option<f64>> {
    fundingkit::breakeven_hours(rate.0, cost).map_err(|e| err(&e))
}

/// Carry of a position, in the units of `notional`.
#[napi(object)]
pub struct Carry {
    /// Funding earned over the hold.
    pub gross: f64,
    /// Trading costs.
    pub fees: f64,
    /// gross - fees.
    pub net: f64,
    /// Net return as a simple annual rate (APR), decimal.
    pub apr: f64,
}

/// Carry of holding `notional` for `hold` at `rate`, paying `cost` (decimal of notional) once.
#[napi]
pub fn net_carry(
    rate: &Rate,
    #[napi(ts_arg_type = "string | number")] hold: Either3<String, f64, Unknown<'_>>,
    cost: f64,
    notional: f64,
) -> Result<Carry> {
    let c = fundingkit::net_carry(rate.0, interval(hold)?, cost, notional).map_err(|e| err(&e))?;
    Ok(Carry {
        gross: c.gross,
        fees: c.fees,
        net: c.net,
        apr: c.apr,
    })
}

/// Funding earned short `shortLeg` and long `longLeg`, per the shorter interval.
#[napi]
pub fn spread(short_leg: &Rate, long_leg: &Rate) -> Result<Rate> {
    fundingkit::spread(short_leg.0, long_leg.0)
        .map(Rate)
        .map_err(|e| err(&e))
}

mod venue_api;

mod margin_api;
pub mod stats_api;

fn read_rates(rates: Vec<RateLike>) -> Result<Vec<fundingkit::Rate>> {
    let mut core = Vec::with_capacity(rates.len());
    for r in rates {
        let i = match r.interval {
            Either::A(s) => fundingkit::Interval::parse(&s),
            Either::B(ms) => fundingkit::Interval::from_ms_f64(ms),
        }
        .map_err(|e| err(&e))?;
        core.push(fundingkit::Rate::new(r.value, i).map_err(|e| err(&e))?);
    }
    Ok(core)
}

#[napi]
pub fn backtest_json(input: String) -> Result<String> {
    fundingkit::backtest::backtest_json(&input).map_err(|e| err(&e))
}

/// Carry curve and implied rates: `name` is `implied_rate`, `convert_rate`,
/// `funding_point`, `basis_point`, `rate_point` or `curve`; JSON in, JSON out.
#[napi]
pub fn carry_json(name: String, input: String) -> Result<String> {
    fundingkit::carry::carry_json(&name, &input).map_err(|e| err(&e))
}

/// P&L attribution, equity curves and metrics: `name` is `attribute`,
/// `attribute_ledger`, `equity_curve` or `metrics`; JSON in, JSON out.
#[napi]
pub fn pnl_json(name: String, input: String) -> Result<String> {
    fundingkit::pnl::pnl_json(&name, &input).map_err(|e| err(&e))
}
