//! WebAssembly bindings (wasm-bindgen) for browsers and edge runtimes.

use wasm_bindgen::prelude::*;

fn err(e: &fundingkit::Error) -> JsError {
    JsError::new(&e.to_string())
}

fn interval(v: &JsValue) -> Result<fundingkit::Interval, JsError> {
    let r = if let Some(s) = v.as_string() {
        fundingkit::Interval::parse(&s)
    } else if let Some(ms) = v.as_f64() {
        fundingkit::Interval::from_ms_f64(ms)
    } else {
        Err(fundingkit::Error::new(
            fundingkit::ErrorCode::InvalidInterval,
            "interval must be a string like \"8h\" or a whole number of ms",
        ))
    };
    r.map_err(|e| err(&e))
}

/// A funding rate: decimal fraction per interval (`new Rate(0.0001, "1h")` = 0.01% per hour).
#[wasm_bindgen]
#[derive(Clone, Copy)]
pub struct Rate(fundingkit::Rate);

#[wasm_bindgen]
impl Rate {
    /// `interval` is a string like `"8h"` or a whole number of milliseconds.
    #[wasm_bindgen(constructor)]
    pub fn new(value: f64, interval_: &JsValue) -> Result<Rate, JsError> {
        fundingkit::Rate::new(value, interval(interval_)?)
            .map(Rate)
            .map_err(|e| err(&e))
    }

    /// Decimal rate per `intervalMs`.
    #[wasm_bindgen(getter)]
    pub fn value(&self) -> f64 {
        self.0.value()
    }

    /// The interval the rate applies to, in milliseconds.
    #[wasm_bindgen(getter, js_name = intervalMs)]
    #[allow(clippy::cast_precision_loss)] // intervals are <= 2^53 - 1
    pub fn interval_ms(&self) -> f64 {
        self.0.interval().as_ms() as f64
    }

    /// The interval as a short string, e.g. "8h".
    #[wasm_bindgen(getter)]
    pub fn interval(&self) -> String {
        self.0.interval().to_string()
    }
}

/// Express `rate` per a different interval by linear scaling: 0.0001 per 1h → 0.0008 per 8h.
#[wasm_bindgen(js_name = toInterval)]
pub fn to_interval(rate: &Rate, interval_: &JsValue) -> Result<Rate, JsError> {
    fundingkit::to_interval(rate.0, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

fn core<T>(r: Result<T, fundingkit::Error>) -> Result<T, JsError> {
    r.map_err(|e| err(&e))
}

fn invalid(detail: &str) -> JsError {
    err(&fundingkit::Error::new(
        fundingkit::ErrorCode::InvalidArgument,
        detail,
    ))
}

fn get(obj: &JsValue, key: &str) -> JsValue {
    js_sys::Reflect::get(obj, &JsValue::from_str(key)).unwrap_or(JsValue::UNDEFINED)
}

fn num(v: &JsValue, what: &str) -> Result<f64, JsError> {
    v.as_f64()
        .ok_or_else(|| invalid(&format!("{what} must be a number")))
}

fn array(v: &JsValue, what: &str) -> Result<js_sys::Array, JsError> {
    if js_sys::Array::is_array(v) {
        Ok(js_sys::Array::from(v))
    } else {
        Err(invalid(&format!("{what} must be an array")))
    }
}

fn object(fields: &[(&str, f64)]) -> JsValue {
    let o = js_sys::Object::new();
    for (k, v) in fields {
        let _ = js_sys::Reflect::set(&o, &JsValue::from_str(k), &JsValue::from_f64(*v));
    }
    o.into()
}

/// Turn a quoted number into a Rate: `normalize(0.01, "percent", "1h")` is `Rate(0.0001, "1h")`.
#[wasm_bindgen]
pub fn normalize(value: f64, unit: &str, interval_: &JsValue) -> Result<Rate, JsError> {
    let unit = core(fundingkit::RateUnit::parse(unit))?;
    core(fundingkit::normalize(value, unit, interval(interval_)?)).map(Rate)
}

/// Annual rate of `rate` as a decimal: "simple" (APR) or "compound" (APY), 365-day year.
#[wasm_bindgen]
pub fn annualize(rate: &Rate, method: &str) -> Result<f64, JsError> {
    core(fundingkit::annualize(
        rate.0,
        core(fundingkit::Method::parse(method))?,
    ))
}

/// The per-`interval` Rate whose annual rate is `annual`.
#[wasm_bindgen]
pub fn deannualize(annual: f64, method: &str, interval_: &JsValue) -> Result<Rate, JsError> {
    let m = core(fundingkit::Method::parse(method))?;
    core(fundingkit::deannualize(annual, m, interval(interval_)?)).map(Rate)
}

/// Realized annual rate of consecutive rates (`Rate` or `{ value, interval }`).
#[wasm_bindgen(js_name = annualizeHistory)]
pub fn annualize_history(rates: &JsValue, method: &str) -> Result<f64, JsError> {
    let v = read_rates(rates)?;
    core(fundingkit::annualize_history(
        &v,
        core(fundingkit::Method::parse(method))?,
    ))
}

/// Cost of opening and closing every leg (`{ maker, taker }` in bps) once, as a
/// decimal of one leg's notional.
#[wasm_bindgen(js_name = roundTripCost)]
pub fn round_trip_cost(legs: &JsValue, maker_fraction: f64) -> Result<f64, JsError> {
    let mut v = Vec::new();
    for l in array(legs, "legs")?.iter() {
        let maker = core(fundingkit::Bps::new(num(&get(&l, "maker"), "maker")?))?;
        let taker = core(fundingkit::Bps::new(num(&get(&l, "taker"), "taker")?))?;
        v.push(fundingkit::Fees::new(maker, taker));
    }
    core(fundingkit::round_trip_cost(&v, maker_fraction))
}

/// Fill `qty` against one side of a book: `levels` is `[[price, size], ...]`, best first.
/// Returns `{ avgPrice, worstPrice, slippage }`.
#[wasm_bindgen(js_name = walkBook)]
pub fn walk_book(levels: &JsValue, side: &str, qty: f64) -> Result<JsValue, JsError> {
    let side = core(fundingkit::Side::parse(side))?;
    let mut book = Vec::new();
    for l in array(levels, "levels")?.iter() {
        let l = array(&l, "each level")?;
        if l.length() != 2 {
            return Err(invalid("each level must be [price, size]"));
        }
        book.push(fundingkit::BookLevel {
            price: num(&l.get(0), "price")?,
            size: num(&l.get(1), "size")?,
        });
    }
    let f = core(fundingkit::walk_book(&book, side, qty))?;
    Ok(object(&[
        ("avgPrice", f.avg_price),
        ("worstPrice", f.worst_price),
        ("slippage", f.slippage),
    ]))
}

/// Hours until funding at `rate` pays back `cost` (decimal of notional); null if never.
#[wasm_bindgen(js_name = breakevenHours)]
pub fn breakeven_hours(rate: &Rate, cost: f64) -> Result<JsValue, JsError> {
    Ok(core(fundingkit::breakeven_hours(rate.0, cost))?.map_or(JsValue::NULL, JsValue::from_f64))
}

/// Carry of holding `notional` for `hold` at `rate`, paying `cost` once.
/// Returns `{ gross, fees, net, apr }`.
#[wasm_bindgen(js_name = netCarry)]
pub fn net_carry(
    rate: &Rate,
    hold: &JsValue,
    cost: f64,
    notional: f64,
) -> Result<JsValue, JsError> {
    let c = core(fundingkit::net_carry(
        rate.0,
        interval(hold)?,
        cost,
        notional,
    ))?;
    Ok(object(&[
        ("gross", c.gross),
        ("fees", c.fees),
        ("net", c.net),
        ("apr", c.apr),
    ]))
}

/// Funding earned short `shortLeg` and long `longLeg`, per the shorter interval.
#[wasm_bindgen]
pub fn spread(short_leg: &Rate, long_leg: &Rate) -> Result<Rate, JsError> {
    core(fundingkit::spread(short_leg.0, long_leg.0)).map(Rate)
}

mod venue_api;

mod margin_api;
mod stats_api;

fn read_rates(rates: &JsValue) -> Result<Vec<fundingkit::Rate>, JsError> {
    let mut v = Vec::new();
    for r in array(rates, "rates")?.iter() {
        let i = interval(&get(&r, "interval"))?;
        v.push(core(fundingkit::Rate::new(
            num(&get(&r, "value"), "value")?,
            i,
        ))?);
    }
    Ok(v)
}

#[wasm_bindgen(js_name=backtestJson)]
pub fn backtest_json(input: &str) -> Result<String, JsError> {
    fundingkit::backtest::backtest_json(input).map_err(|e| err(&e))
}

/// Carry curve and implied rates: `name` is `implied_rate`, `convert_rate`,
/// `funding_point`, `basis_point`, `rate_point` or `curve`; JSON in, JSON out.
#[wasm_bindgen(js_name=carryJson)]
pub fn carry_json(name: &str, input: &str) -> Result<String, JsError> {
    fundingkit::carry::carry_json(name, input).map_err(|e| err(&e))
}

/// P&L attribution, equity curves and metrics: `name` is `attribute`,
/// `attribute_ledger`, `equity_curve` or `metrics`; JSON in, JSON out.
#[wasm_bindgen(js_name=pnlJson)]
pub fn pnl_json(name: &str, input: &str) -> Result<String, JsError> {
    fundingkit::pnl::pnl_json(name, input).map_err(|e| err(&e))
}
