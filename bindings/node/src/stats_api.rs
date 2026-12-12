use super::{err, Rate};
use fundingkit::{
    margin::Usd,
    stats::{self, HourlyRate},
};
use napi::bindgen_prelude::Result;
use napi_derive::napi;

fn hourly(rate: &Rate) -> Result<HourlyRate> {
    rate.0.try_into().map_err(|e| err(&e))
}
fn observations(rates: Vec<super::RateLike>) -> Result<Vec<HourlyRate>> {
    super::read_rates(rates)?
        .into_iter()
        .map(|r| r.try_into().map_err(|e| err(&e)))
        .collect()
}
#[napi]
pub fn ema(history: Vec<super::RateLike>, span: f64) -> Result<Rate> {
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
#[napi]
pub fn persistence(history: Vec<super::RateLike>, threshold: &Rate) -> Result<u32> {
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
#[napi]
pub fn regime(current: &Rate, previous: &Rate) -> Result<Vec<String>> {
    let (label, trend) = stats::regime(hourly(current)?, hourly(previous)?);
    Ok(vec![label.to_string(), trend.to_string()])
}
#[napi]
pub fn drawdown(equity: Vec<f64>) -> Result<f64> {
    let values = equity
        .into_iter()
        .map(Usd::new)
        .collect::<std::result::Result<Vec<_>, _>>()
        .map_err(|e| err(&e))?;
    stats::drawdown(&values)
        .map(|d| d.value())
        .map_err(|e| err(&e))
}
#[napi]
pub fn sharpe(history: Vec<super::RateLike>) -> Result<Option<f64>> {
    stats::sharpe(&observations(history)?).map_err(|e| err(&e))
}
