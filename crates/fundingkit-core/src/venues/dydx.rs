use super::{observed, settle, Terms};
use crate::{Error, Interval, Rate};

pub const SOURCE_URL: &str =
    "https://help.dydx.trade/en/articles/166992-default-funding-rates-on-dydx";
pub const VERIFIED_AT: Option<&str> = Some("2026-12-11");

/// Compute the settlement rate from the interval's aggregate premium.
pub fn funding_rate(premium: f64, terms: Terms) -> Result<Rate, Error> {
    if terms.interval != Interval::HOUR {
        return Err(super::invalid("expected hourly settlement"));
    }
    settle(premium, terms, true, 1.0, 0.0)
}

/// Estimate settlement from consecutive premium samples in the current interval.
pub fn predict_next(
    samples: &[f64],
    start_ms: u64,
    now_ms: u64,
    terms: Terms,
) -> Result<Rate, Error> {
    if terms.interval != Interval::HOUR {
        return Err(super::invalid("expected hourly settlement"));
    }
    let prefix = observed(samples, start_ms, now_ms, terms.interval, 60_000)?;
    // Chain samples are signed integer ppm. Add in integer space before
    // truncating the mean toward zero, exactly as AvgInt32 does on chain.
    let mut sum = 0_i64;
    for &sample in prefix {
        let ppm = (sample * 1_000_000.0).round();
        if ppm < f64::from(i32::MIN) || ppm > f64::from(i32::MAX) {
            return Err(super::invalid("sample outside signed ppm range"));
        }
        sum += ppm as i64;
    }
    let mean_ppm = sum / prefix.len() as i64;
    funding_rate(mean_ppm as f64 / 1_000_000.0, terms)
}
