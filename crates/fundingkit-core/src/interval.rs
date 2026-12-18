use crate::error::{Error, ErrorCode};
use std::fmt;

/// A positive length of time, in whole milliseconds.
///
/// The upper bound is `2^53 - 1` ms (about 285,000 years) so that every
/// interval is exactly representable as a JavaScript number and an `f64`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Interval(u64);

const MS: u64 = 1;
const SECOND: u64 = 1_000;
const MINUTE: u64 = 60 * SECOND;
const HOUR: u64 = 60 * MINUTE;
const DAY: u64 = 24 * HOUR;
const WEEK: u64 = 7 * DAY;

impl Interval {
    /// Largest allowed interval: `2^53 - 1` milliseconds.
    pub const MAX_MS: u64 = (1 << 53) - 1;

    /// One hour (Hyperliquid, dYdX funding interval).
    pub const HOUR: Interval = Interval(HOUR);
    /// Eight hours (Binance, Bybit, OKX default funding interval).
    pub const EIGHT_HOURS: Interval = Interval(8 * HOUR);
    /// One day.
    pub const DAY: Interval = Interval(DAY);
    /// 365 days, the year used by simple annualization.
    pub const YEAR_365D: Interval = Interval(365 * DAY);

    /// An interval of `ms` milliseconds. Fails if `ms` is 0 or above [`Interval::MAX_MS`].
    pub fn from_ms(ms: u64) -> Result<Self, Error> {
        if ms == 0 {
            return Err(Error::new(
                ErrorCode::InvalidInterval,
                "interval must be > 0 ms",
            ));
        }
        if ms > Self::MAX_MS {
            return Err(Error::new(
                ErrorCode::InvalidInterval,
                format!("interval {ms} ms exceeds the maximum of 2^53 - 1 ms"),
            ));
        }
        Ok(Interval(ms))
    }

    /// An interval from a floating-point millisecond count, as JavaScript and
    /// JSON deliver it. The number must be finite and a whole number.
    pub fn from_ms_f64(ms: f64) -> Result<Self, Error> {
        if !ms.is_finite() || ms.fract() != 0.0 {
            return Err(Error::new(
                ErrorCode::InvalidInterval,
                format!("interval must be a whole number of ms, got {ms}"),
            ));
        }
        if ms <= 0.0 || ms > Self::MAX_MS as f64 {
            return Err(Error::new(
                ErrorCode::InvalidInterval,
                format!("interval {ms} ms is outside 1..=2^53 - 1"),
            ));
        }
        // In range and integral, so the cast is exact.
        #[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)]
        Self::from_ms(ms as u64)
    }

    /// Parse `"<n><unit>"`, where `n` is ASCII digits and `unit` is one of
    /// `ms`, `s`, `m`, `h`, `d`, `w`. Examples: `"1h"`, `"8h"`, `"30m"`, `"1d"`.
    /// No whitespace, signs or decimals are accepted.
    pub fn parse(s: &str) -> Result<Self, Error> {
        let bad = || {
            Error::new(
                ErrorCode::InvalidInterval,
                format!("cannot parse interval {s:?}; expected e.g. \"1h\", \"8h\", \"30m\""),
            )
        };
        let digits_end = s
            .bytes()
            .position(|b| !b.is_ascii_digit())
            .ok_or_else(bad)?;
        if digits_end == 0 {
            return Err(bad());
        }
        let (num, unit) = s.split_at(digits_end);
        let unit_ms = match unit {
            "ms" => MS,
            "s" => SECOND,
            "m" => MINUTE,
            "h" => HOUR,
            "d" => DAY,
            "w" => WEEK,
            _ => return Err(bad()),
        };
        let n: u64 = num.parse().map_err(|_| {
            Error::new(
                ErrorCode::InvalidInterval,
                format!("interval {s:?} is too large"),
            )
        })?;
        let ms = n.checked_mul(unit_ms).ok_or_else(|| {
            Error::new(
                ErrorCode::InvalidInterval,
                format!("interval {s:?} is too large"),
            )
        })?;
        Self::from_ms(ms)
    }

    /// Length in milliseconds.
    pub const fn as_ms(self) -> u64 {
        self.0
    }
}

impl fmt::Display for Interval {
    /// Shortest exact form: `3600000` ms prints as `1h`, `5400000` as `90m`.
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        for (unit, size) in [
            ("w", WEEK),
            ("d", DAY),
            ("h", HOUR),
            ("m", MINUTE),
            ("s", SECOND),
        ] {
            if self.0 % size == 0 {
                return write!(f, "{}{unit}", self.0 / size);
            }
        }
        write!(f, "{}ms", self.0)
    }
}

impl std::str::FromStr for Interval {
    type Err = Error;
    fn from_str(s: &str) -> Result<Self, Error> {
        Self::parse(s)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_units() {
        assert_eq!(Interval::parse("1h").unwrap().as_ms(), 3_600_000);
        assert_eq!(Interval::parse("8h").unwrap(), Interval::EIGHT_HOURS);
        assert_eq!(Interval::parse("30m").unwrap().as_ms(), 1_800_000);
        assert_eq!(Interval::parse("1d").unwrap(), Interval::DAY);
        assert_eq!(Interval::parse("365d").unwrap(), Interval::YEAR_365D);
        assert_eq!(Interval::parse("1w").unwrap().as_ms(), 604_800_000);
        assert_eq!(Interval::parse("250ms").unwrap().as_ms(), 250);
        assert_eq!(Interval::parse("15s").unwrap().as_ms(), 15_000);
    }

    #[test]
    fn rejects_bad_strings() {
        for s in [
            "",
            "h",
            "0h",
            "1",
            "1H",
            " 1h",
            "1h ",
            "-1h",
            "+1h",
            "1.5h",
            "1x",
            "1hh",
            "１h",
            "99999999999999999999h",
        ] {
            let e = Interval::parse(s).unwrap_err();
            assert_eq!(e.code(), ErrorCode::InvalidInterval, "{s:?}");
        }
    }

    #[test]
    fn bounds() {
        assert!(Interval::from_ms(0).is_err());
        assert!(Interval::from_ms(Interval::MAX_MS).is_ok());
        assert!(Interval::from_ms(Interval::MAX_MS + 1).is_err());
        let max = Interval::MAX_MS as f64;
        assert_eq!(
            Interval::from_ms_f64(max).unwrap().as_ms(),
            Interval::MAX_MS
        );
        assert!(Interval::from_ms_f64(max + 1.0)
            .unwrap_err()
            .detail()
            .contains("outside"));
        assert!(Interval::from_ms_f64(1.5).is_err());
        assert!(Interval::from_ms_f64(f64::NAN).is_err());
        assert!(Interval::from_ms_f64(-1.0).is_err());
        assert!(Interval::from_ms_f64(9_007_199_254_740_992.0).is_err());
        assert_eq!(Interval::from_ms_f64(3_600_000.0).unwrap(), Interval::HOUR);
    }

    #[test]
    fn displays_shortest_unit() {
        assert_eq!(Interval::HOUR.to_string(), "1h");
        assert_eq!(Interval::parse("90m").unwrap().to_string(), "90m");
        assert_eq!(Interval::parse("60m").unwrap().to_string(), "1h");
        assert_eq!(Interval::parse("1500ms").unwrap().to_string(), "1500ms");
        assert_eq!(Interval::parse("14d").unwrap().to_string(), "2w");
    }
}
