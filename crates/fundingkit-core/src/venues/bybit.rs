use super::{mean, settle, Terms};
use crate::{Error, Rate};

pub const SOURCE_URL: &str = "https://announcements.bybit.com/en/article/update-to-funding-rate-calculation-formula-for-perpetual-contracts--art9f3b40f8766e/";
pub const VERIFIED_AT: Option<&str> = None;

/// Compute the settlement rate from the interval's aggregate premium.
pub fn funding_rate(premium: f64, terms: Terms) -> Result<Rate, Error> {
    settle(premium, terms, false, 1.0)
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
