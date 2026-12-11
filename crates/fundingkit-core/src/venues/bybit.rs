use super::{mean, settle, Terms};
use crate::{Error, Rate};

pub const SOURCE_URL: &str =
    "https://www.bybit.com/en/help-center/article/Introduction-to-Funding-Rate";
pub const VERIFIED_AT: Option<&str> = Some("2026-12-11");

/// Compute the settlement rate from the interval's aggregate premium.
pub fn funding_rate(premium: f64, terms: Terms) -> Result<Rate, Error> {
    settle(premium, terms, false, 1.0, 0.0005)
}

/// Estimate settlement from consecutive premium samples in the current interval.
pub fn predict_next(
    samples: &[f64],
    start_ms: u64,
    now_ms: u64,
    terms: Terms,
) -> Result<Rate, Error> {
    let premium = mean(samples, start_ms, now_ms, terms.interval, 60_000, true)?;
    funding_rate(premium, terms)
}
