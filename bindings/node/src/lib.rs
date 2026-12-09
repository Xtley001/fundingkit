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
