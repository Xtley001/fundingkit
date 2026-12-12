//! Statistics of contiguous hourly observations in chronological order.
use crate::margin::{Fraction, Usd};
use crate::{
    units::{checked, invalid},
    Error, Interval, Rate,
};

#[derive(Clone, Copy, Debug)]
pub struct HourlyRate(Rate);
impl TryFrom<Rate> for HourlyRate {
    type Error = Error;
    fn try_from(rate: Rate) -> Result<Self, Error> {
        if rate.interval().as_ms() != 3_600_000 {
            return Err(invalid("expected a rate per hour"));
        }
        Ok(Self(rate))
    }
}
impl HourlyRate {
    pub fn rate(self) -> Rate {
        self.0
    }
    fn value(self) -> f64 {
        self.0.value()
    }
}

pub fn ema(history: &[HourlyRate], span: u32) -> Result<HourlyRate, Error> {
    let (first, rest) = history
        .split_first()
        .ok_or_else(|| invalid("EMA requires hourly observations"))?;
    if span == 0 {
        return Err(invalid("EMA span must be positive"));
    }
    let alpha = 2.0 / (f64::from(span) + 1.0);
    let result = rest.iter().fold(first.value(), |previous, next| {
        (1.0 - alpha) * previous + alpha * next.value()
    });
    Rate::new(result, Interval::from_ms(3_600_000)?)?.try_into()
}
pub fn persistence(history: &[HourlyRate], threshold: HourlyRate) -> usize {
    history
        .iter()
        .rev()
        .take_while(|r| r.value() >= threshold.value())
        .count()
}

/// Osprey market-average thresholds and absolute hourly trend band.
pub fn regime(current: HourlyRate, previous: HourlyRate) -> (&'static str, &'static str) {
    let avg = current.value();
    let label = if avg > 0.0005 {
        "HOT"
    } else if avg > 0.0001 {
        "NEUTRAL"
    } else {
        "COLD"
    };
    let delta = avg - previous.value();
    let trend = if delta > 0.000005 {
        "rising"
    } else if delta < -0.000005 {
        "falling"
    } else {
        "stable"
    };
    (label, trend)
}
pub fn drawdown(equity: &[Usd]) -> Result<Fraction, Error> {
    let mut peak = equity
        .first()
        .ok_or_else(|| invalid("drawdown needs initial equity"))?
        .value();
    if peak <= 0.0 {
        return Err(invalid("initial equity must be positive"));
    }
    let mut deepest = 0.0_f64;
    for value in equity {
        peak = peak.max(value.value());
        deepest = deepest.max(1.0 - value.value() / peak);
    }
    Fraction::new(deepest)
}
/// Sample standard deviation, zero risk-free rate, 365-day annualization.
pub fn sharpe(history: &[HourlyRate]) -> Result<Option<f64>, Error> {
    if history.len() < 2 {
        return Ok(None);
    }
    let mut mean = 0.0;
    let mut m2 = 0.0;
    for (i, x) in history.iter().enumerate() {
        let delta = x.value() - mean;
        mean += delta / (i + 1) as f64;
        m2 += delta * (x.value() - mean);
    }
    checked("hourly return variance", m2)?;
    if m2 == 0.0 {
        return Ok(None);
    }
    checked(
        "Sharpe",
        mean / libm::sqrt(m2 / (history.len() - 1) as f64) * libm::sqrt(8760.0),
    )
    .map(Some)
}
