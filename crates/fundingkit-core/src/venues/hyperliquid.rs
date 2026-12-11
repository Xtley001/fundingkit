use super::{mean, settle, Terms};
use crate::{Error, Interval, Rate};

pub const SOURCE_URL: &str = "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding";
pub const VERIFIED_AT: Option<&str> = None;

/// Compute the settlement rate from the interval's aggregate premium.
pub fn funding_rate(premium: f64, terms: Terms, multiplier: f64) -> Result<Rate, Error> {
    if terms.interval != Interval::HOUR {
        return Err(super::invalid("expected hourly settlement"));
    }
    if !(0.0..=10.0).contains(&multiplier) {
        return Err(super::invalid("multiplier outside 0..=10"));
    }
    settle(premium, terms, false, multiplier)
}

/// Estimate settlement from consecutive premium samples in the current interval.
pub fn predict_next(
    samples: &[f64],
    start_ms: u64,
    now_ms: u64,
    terms: Terms,
    multiplier: f64,
) -> Result<Rate, Error> {
    let premium = mean(samples, start_ms, now_ms, terms.interval, 5_000, false)?;
    funding_rate(premium, terms, multiplier)
}
