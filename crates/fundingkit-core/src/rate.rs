use crate::error::{Error, ErrorCode};
use crate::interval::Interval;

/// A funding rate as a decimal fraction per interval: `0.0001` per `1h`
/// means 0.01% of notional paid every hour.
///
/// A `Rate` cannot exist without its interval, so 1h and 8h rates cannot be
/// mixed up. The value is always finite; negative rates are allowed
/// (shorts pay longs).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Rate {
    value: f64,
    interval: Interval,
}

impl Rate {
    /// A rate of `value` per `interval`. Fails if `value` is NaN or infinite.
    pub fn new(value: f64, interval: Interval) -> Result<Self, Error> {
        if !value.is_finite() {
            return Err(Error::new(
                ErrorCode::NonFiniteRate,
                format!("rate value must be finite, got {value}"),
            ));
        }
        Ok(Rate { value, interval })
    }

    /// The decimal rate per [`Rate::interval`].
    pub const fn value(self) -> f64 {
        self.value
    }

    /// The interval the rate applies to.
    pub const fn interval(self) -> Interval {
        self.interval
    }
}

/// Express `rate` per a different interval, by linear (simple) scaling:
/// `value × target / source`.
///
/// `0.0001 per 1h` becomes `0.0008 per 8h`. This is how venues quote rates
/// across intervals; it is not compounding. Converting to the same interval
/// returns the value unchanged. When one interval is a whole multiple of the
/// other (1h ↔ 8h, 8h ↔ 1d, …) the result is correctly rounded; otherwise it
/// is within 2 ulp of the exact value.
///
/// Fails with [`ErrorCode::Overflow`] if the result is not a finite `f64`.
pub fn to_interval(rate: Rate, target: Interval) -> Result<Rate, Error> {
    let (s, t) = (rate.interval.as_ms(), target.as_ms());
    // Both are <= 2^53 - 1, so these conversions and the integer quotients
    // below are exact.
    #[allow(clippy::cast_precision_loss)]
    let value = if t == s {
        rate.value
    } else if t % s == 0 {
        rate.value * (t / s) as f64
    } else if s % t == 0 {
        rate.value / (s / t) as f64
    } else {
        let v = rate.value * t as f64 / s as f64;
        if v.is_finite() {
            v
        } else {
            // `value * t` can overflow even when the result would not.
            let scaled = rate.value * (t as f64 / s as f64);
            // On this rare path, always settle overflow with the exact ratio.
            at_overflow_boundary(rate.value, s, t, scaled)
        }
    };
    if !value.is_finite() {
        return Err(Error::new(
            ErrorCode::Overflow,
            format!(
                "{} per {} is too large to express per {}",
                rate.value, rate.interval, target
            ),
        ));
    }
    Ok(Rate {
        value,
        interval: target,
    })
}

// When rounding the interval ratio could change an overflow decision, compare
// the exact rational magnitude with (2^54 - 1) * 2^970, the rounding midpoint.
// The input is normal here. Its significand times t fits in 106 bits.
fn at_overflow_boundary(value: f64, s: u64, t: u64, estimate: f64) -> f64 {
    let bits = value.abs().to_bits();
    let exponent = (bits >> 52) as u32;
    // A normal number has an implicit leading one above its 52 fraction bits.
    let fraction = bits & ((1 << 52) - 1);
    let significand = (1 << 52) + fraction;
    let product = u128::from(significand) * u128::from(t);
    // value = significand * 2^(exponent - 1075).
    let aligned = if exponent > 2045 {
        product << 1
    } else {
        product.checked_shr(2045 - exponent).unwrap_or(0)
    };
    let midpoint = ((1u128 << 54) - 1) * u128::from(s);
    if aligned >= midpoint {
        f64::INFINITY.copysign(value)
    } else {
        estimate.abs().min(f64::MAX).copysign(value)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn r(v: f64, i: &str) -> Rate {
        Rate::new(v, Interval::parse(i).unwrap()).unwrap()
    }

    #[test]
    fn hourly_to_eight_hourly() {
        let out = to_interval(r(0.0001, "1h"), Interval::EIGHT_HOURS).unwrap();
        assert_eq!(out.value(), 0.0008);
        assert_eq!(out.interval(), Interval::EIGHT_HOURS);
    }

    #[test]
    fn eight_hourly_to_hourly_is_exact_division() {
        let out = to_interval(r(0.0008, "8h"), Interval::HOUR).unwrap();
        assert_eq!(out.value(), 0.0008 / 8.0);
    }

    #[test]
    fn same_interval_is_identity() {
        let x = r(0.000_123_456_789, "8h");
        assert_eq!(to_interval(x, Interval::EIGHT_HOURS).unwrap(), x);
    }

    #[test]
    fn rejects_non_finite() {
        for v in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
            assert_eq!(
                Rate::new(v, Interval::HOUR).unwrap_err().code(),
                ErrorCode::NonFiniteRate
            );
        }
    }

    #[test]
    fn overflow_is_an_error() {
        let e = to_interval(r(1e308, "1ms"), Interval::DAY).unwrap_err();
        assert_eq!(e.code(), ErrorCode::Overflow);
    }

    #[test]
    fn overflow_boundary_agrees_with_exact_rational_scaling() {
        // Exact integer ratios bracket the midpoint between MAX and infinity.
        for sign in [-1.0, 1.0] {
            // A normal value in the highest exponent bin needs the left shift.
            let high = Rate::new(sign * 1.4e308, Interval::from_ms(3).unwrap()).unwrap();
            assert_eq!(
                to_interval(high, Interval::from_ms(4).unwrap())
                    .unwrap_err()
                    .code(),
                ErrorCode::Overflow
            );
            let scale = |v, s, t| {
                let rate = Rate::new(sign * v, Interval::from_ms(s).unwrap()).unwrap();
                to_interval(rate, Interval::from_ms(t).unwrap())
            };
            assert_eq!(
                scale(7.433634784906103e307, 623347347958, 1507455343830)
                    .unwrap_err()
                    .code(),
                ErrorCode::Overflow
            );
            assert_eq!(
                scale(6.409371266479089e307, 71999863749, 201944395778)
                    .unwrap()
                    .value(),
                sign * f64::MAX
            );
        }
    }

    #[test]
    fn large_but_representable_does_not_spuriously_overflow() {
        // 1e300 × 1e10 overflows, but 1e300 × (1e10 / 3e9) does not.
        let x = Rate::new(1e300, Interval::from_ms(3_000_000_000).unwrap()).unwrap();
        let out = to_interval(x, Interval::from_ms(10_000_000_000).unwrap()).unwrap();
        assert!((out.value() / 3.333_333_333_333_333e300 - 1.0).abs() < 1e-15);
    }
}
