//! Units: basis points, quoted-rate units and `normalize`.
//!
//! Sign convention used everywhere in fundingkit: a **positive funding rate
//! means longs pay shorts**. A short perp therefore *earns* a positive rate.

use crate::error::{Error, ErrorCode};
use crate::interval::Interval;
use crate::rate::Rate;

pub(crate) fn invalid(detail: impl Into<String>) -> Error {
    Error::new(ErrorCode::InvalidArgument, detail)
}

pub(crate) fn overflow(detail: impl Into<String>) -> Error {
    Error::new(ErrorCode::Overflow, detail)
}

/// `v` if it is finite, else an `invalid_argument` error naming `what`.
pub(crate) fn finite(what: &str, v: f64) -> Result<f64, Error> {
    if v.is_finite() {
        Ok(v)
    } else {
        Err(invalid(format!("{what} must be finite, got {v}")))
    }
}

/// `v` if it is finite, else an `overflow` error naming `what`.
pub(crate) fn checked(what: &str, v: f64) -> Result<f64, Error> {
    if v.is_finite() {
        Ok(v)
    } else {
        Err(overflow(format!("{what} is too large to represent")))
    }
}

/// Basis points: 1 bp = 0.01% = 0.0001 as a decimal. Fees are quoted in bps.
/// Negative values are allowed (maker rebates).
#[derive(Debug, Clone, Copy, PartialEq, PartialOrd)]
pub struct Bps(f64);

impl Bps {
    /// `value` basis points. Fails with `invalid_argument` if not finite.
    pub fn new(value: f64) -> Result<Self, Error> {
        finite("bps", value).map(Bps)
    }

    /// The number of basis points.
    pub const fn value(self) -> f64 {
        self.0
    }

    /// As a decimal fraction: `Bps(2.5)` → `0.00025`.
    pub fn to_decimal(self) -> f64 {
        self.0 / 10_000.0
    }
}

/// How a raw rate number is quoted.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum RateUnit {
    /// `0.0001` means 0.01%.
    Decimal,
    /// `0.01` means 0.01%.
    Percent,
    /// `1` means 0.01%.
    Bps,
}

impl RateUnit {
    /// Parse `"decimal"`, `"percent"` or `"bps"`.
    pub fn parse(s: &str) -> Result<Self, Error> {
        match s {
            "decimal" => Ok(RateUnit::Decimal),
            "percent" => Ok(RateUnit::Percent),
            "bps" => Ok(RateUnit::Bps),
            _ => Err(invalid(format!(
                "unknown rate unit {s:?}; expected \"decimal\", \"percent\" or \"bps\""
            ))),
        }
    }
}

/// Turn a quoted number into a [`Rate`]: `normalize(0.01, Percent, 1h)` is
/// `Rate(0.0001, 1h)`. The interval is required: there is no default.
///
/// Fails with `non_finite_rate` if `value` is NaN or infinite.
pub fn normalize(value: f64, unit: RateUnit, interval: Interval) -> Result<Rate, Error> {
    let decimal = match unit {
        RateUnit::Decimal => value,
        RateUnit::Percent => value / 100.0,
        RateUnit::Bps => value / 10_000.0,
    };
    Rate::new(decimal, interval)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn units() {
        let h = Interval::HOUR;
        assert_eq!(
            normalize(0.0001, RateUnit::Decimal, h).unwrap().value(),
            0.0001
        );
        assert_eq!(
            normalize(0.01, RateUnit::Percent, h).unwrap().value(),
            0.0001
        );
        assert_eq!(normalize(1.0, RateUnit::Bps, h).unwrap().value(), 0.0001);
        assert_eq!(normalize(-2.5, RateUnit::Bps, h).unwrap().value(), -0.00025);
        assert_eq!(normalize(1.0, RateUnit::Bps, h).unwrap().interval(), h);
        assert_eq!(
            normalize(f64::NAN, RateUnit::Percent, h)
                .unwrap_err()
                .code(),
            ErrorCode::NonFiniteRate
        );
    }

    #[test]
    fn parse_units() {
        assert_eq!(RateUnit::parse("decimal").unwrap(), RateUnit::Decimal);
        assert_eq!(RateUnit::parse("percent").unwrap(), RateUnit::Percent);
        assert_eq!(RateUnit::parse("bps").unwrap(), RateUnit::Bps);
        for bad in ["", "Percent", "%", "bp"] {
            assert_eq!(
                RateUnit::parse(bad).unwrap_err().code(),
                ErrorCode::InvalidArgument
            );
        }
    }

    #[test]
    fn bps() {
        assert_eq!(Bps::new(2.5).unwrap().to_decimal(), 0.00025);
        assert_eq!(Bps::new(-1.0).unwrap().value(), -1.0);
        assert_eq!(
            Bps::new(f64::INFINITY).unwrap_err().code(),
            ErrorCode::InvalidArgument
        );
        assert!(checked("x", f64::INFINITY).is_err());
        assert_eq!(checked("x", 1.0).unwrap(), 1.0);
    }
}
