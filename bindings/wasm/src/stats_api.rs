use super::{err, Rate};
use fundingkit::{
    margin::Usd,
    stats::{self, HourlyRate},
};
use wasm_bindgen::prelude::*;

fn hourly(rate: &Rate) -> Result<HourlyRate, JsError> {
    rate.0.try_into().map_err(|e| err(&e))
}
fn observations(rates: &JsValue) -> Result<Vec<HourlyRate>, JsError> {
    super::read_rates(rates)?
        .into_iter()
        .map(|r| r.try_into().map_err(|e| err(&e)))
        .collect()
}
#[wasm_bindgen(js_name=ema)]
pub fn ema(history: &JsValue, span: f64) -> Result<Rate, JsError> {
    if span.fract() != 0.0 || !(1.0..=f64::from(u32::MAX)).contains(&span) {
        return Err(err(&fundingkit::Error::new(
            fundingkit::ErrorCode::InvalidArgument,
            "expected a positive integer span",
        )));
    }
    stats::ema(&observations(history)?, span as u32)
        .map(|r| Rate(r.rate()))
        .map_err(|e| err(&e))
}
#[wasm_bindgen(js_name=persistence)]
pub fn persistence(history: &JsValue, threshold: &Rate) -> Result<u32, JsError> {
    u32::try_from(stats::persistence(
        &observations(history)?,
        hourly(threshold)?,
    ))
    .map_err(|_| {
        err(&fundingkit::Error::new(
            fundingkit::ErrorCode::Overflow,
            "history too long",
        ))
    })
}
#[wasm_bindgen(js_name=regime)]
pub fn regime(current: &Rate, previous: &Rate) -> Result<Vec<String>, JsError> {
    let (label, trend) = stats::regime(hourly(current)?, hourly(previous)?);
    Ok(vec![label.to_string(), trend.to_string()])
}
#[wasm_bindgen(js_name=drawdown)]
pub fn drawdown(equity: Vec<f64>) -> Result<f64, JsError> {
    let values = equity
        .into_iter()
        .map(Usd::new)
        .collect::<std::result::Result<Vec<_>, _>>()
        .map_err(|e| err(&e))?;
    stats::drawdown(&values)
        .map(|d| d.value())
        .map_err(|e| err(&e))
}
#[wasm_bindgen(js_name=sharpe)]
pub fn sharpe(history: &JsValue) -> Result<Option<f64>, JsError> {
    stats::sharpe(&observations(history)?).map_err(|e| err(&e))
}
