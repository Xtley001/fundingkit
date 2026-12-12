use super::{err, Rate};
use fundingkit::{
    margin::Usd,
    stats::{self, HourlyRate},
};
use pyo3::prelude::*;

fn hourly(rate: &Rate) -> PyResult<HourlyRate> {
    rate.0.try_into().map_err(|e| err(&e))
}
fn observations(rates: Vec<PyRef<'_, Rate>>) -> PyResult<Vec<HourlyRate>> {
    rates.iter().map(|r| hourly(r)).collect()
}
#[pyfunction]
pub fn ema(history: Vec<PyRef<'_, Rate>>, span: u32) -> PyResult<Rate> {
    stats::ema(&observations(history)?, span)
        .map(|r| Rate(r.rate()))
        .map_err(|e| err(&e))
}
#[pyfunction]
pub fn persistence(history: Vec<PyRef<'_, Rate>>, threshold: &Rate) -> PyResult<u32> {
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
#[pyfunction]
pub fn regime(current: &Rate, previous: &Rate) -> PyResult<Vec<String>> {
    let (label, trend) = stats::regime(hourly(current)?, hourly(previous)?);
    Ok(vec![label.to_string(), trend.to_string()])
}
#[pyfunction]
pub fn drawdown(equity: Vec<f64>) -> PyResult<f64> {
    let values = equity
        .into_iter()
        .map(Usd::new)
        .collect::<std::result::Result<Vec<_>, _>>()
        .map_err(|e| err(&e))?;
    stats::drawdown(&values)
        .map(|d| d.value())
        .map_err(|e| err(&e))
}
#[pyfunction]
pub fn sharpe(history: Vec<PyRef<'_, Rate>>) -> PyResult<Option<f64>> {
    stats::sharpe(&observations(history)?).map_err(|e| err(&e))
}
