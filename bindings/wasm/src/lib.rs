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
