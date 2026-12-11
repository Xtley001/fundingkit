//! Settlement from a venue-aggregated premium and prediction from consecutive
//! premium slots starting at the settlement window's left edge.
use crate::{to_interval, Error, ErrorCode, Interval, Rate};

pub mod binance;
pub mod bybit;
pub mod dydx;
pub mod hyperliquid;
pub mod okx;

/// Limits are fractions per settlement interval. Interest is eight-hourly
/// except for dYdX, where it is quoted per settlement interval.
#[derive(Clone, Copy, Debug)]
pub struct Terms {
    pub interval: Interval,
    pub interest: f64,
    pub floor: f64,
    pub cap: f64,
}

fn invalid(detail: &str) -> Error {
    Error::new(ErrorCode::InvalidArgument, detail)
}

fn settle(
    premium: f64,
    terms: Terms,
    hourly_interest: bool,
    multiplier: f64,
    damper: f64,
) -> Result<Rate, Error> {
    if ![premium, terms.interest, terms.cap, terms.floor, multiplier]
        .iter()
        .all(|x| x.is_finite())
        || terms.floor > terms.cap
    {
        return Err(invalid(
            "expected finite premium and terms with ordered limits",
        ));
    }
    let base = if hourly_interest {
        premium
    } else {
        // Return interest exactly throughout the flat part of the clamp.
        terms.interest.clamp(premium - damper, premium + damper)
    };
    let scaled = to_interval(Rate::new(base, Interval::EIGHT_HOURS)?, terms.interval)?.value();
    let value = if hourly_interest {
        scaled + terms.interest
    } else {
        scaled * multiplier
    };
    Rate::new(value.clamp(terms.floor, terms.cap), terms.interval)
}

/// Slot i is observed at start_ms + i * cadence. Future slots, if supplied,
/// have no influence on the result. Gaps must be resolved before calling.
fn observed(
    samples: &[f64],
    start_ms: u64,
    now_ms: u64,
    interval: Interval,
    cadence: u64,
) -> Result<&[f64], Error> {
    let duration = interval.as_ms();
    let elapsed = now_ms
        .checked_sub(start_ms)
        .ok_or_else(|| invalid("before window"))?;
    if elapsed > duration || duration % cadence != 0 || samples.len() as u64 > duration / cadence {
        return Err(invalid(
            "premium samples or observation time outside window",
        ));
    }
    let count = (samples.len() as u64).min(1 + elapsed / cadence) as usize;
    let prefix = &samples[..count];
    if prefix.is_empty() || prefix.iter().any(|x| !x.is_finite()) {
        return Err(invalid("expected finite observed premium samples"));
    }
    Ok(prefix)
}

fn mean(
    samples: &[f64],
    start_ms: u64,
    now_ms: u64,
    interval: Interval,
    cadence: u64,
    weighted: bool,
) -> Result<f64, Error> {
    let mut total = 0.0;
    let mut weights = 0.0;
    for (i, &sample) in observed(samples, start_ms, now_ms, interval, cadence)?
        .iter()
        .enumerate()
    {
        let weight = if weighted { (i + 1) as f64 } else { 1.0 };
        total += sample * weight;
        weights += weight;
    }
    Ok(total / weights)
}

mod venue;
pub use venue::{Adjustment, Venue};
