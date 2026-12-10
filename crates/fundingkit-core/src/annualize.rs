//! Annualization: simple (APR) and compound (APY), both directions, and
//! from a history of rates. The year is 365 days. The method is always explicit.

use crate::error::Error;
use crate::interval::Interval;
use crate::rate::{to_interval, Rate};
use crate::units::{checked, finite, invalid};

/// How to annualize.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Method {
    /// APR: linear scaling, `r × periods_per_year`. What venues display.
    Simple,
    /// APY: reinvested every interval, `(1 + r)^periods_per_year − 1`.
    Compound,
}

impl Method {
    /// Parse `"simple"` or `"compound"`.
    pub fn parse(s: &str) -> Result<Self, Error> {
        match s {
            "simple" => Ok(Method::Simple),
            "compound" => Ok(Method::Compound),
            _ => Err(invalid(format!(
                "unknown annualization method {s:?}; expected \"simple\" or \"compound\""
            ))),
        }
    }
}

#[allow(clippy::cast_precision_loss)] // intervals are <= 2^53 - 1
fn periods_per_year(interval: Interval) -> f64 {
    Interval::YEAR_365D.as_ms() as f64 / interval.as_ms() as f64
}

fn above_minus_one(what: &str, r: f64) -> Result<f64, Error> {
    if r > -1.0 {
        Ok(r)
    } else {
        Err(invalid(format!(
            "compounding needs {what} > -1 (a loss of 100% or more cannot be reinvested), got {r}"
        )))
    }
}

/// Annual rate of `rate` as a decimal: `0.0001` per 1h is `0.876` simple and
/// `≈ 1.4012` compound (`1.0001^8760 − 1`).
///
/// Compound fails with `invalid_argument` if the rate is −100% or less, and
/// either method fails with `overflow` if the result is not a finite `f64`.
pub fn annualize(rate: Rate, method: Method) -> Result<f64, Error> {
    match method {
        Method::Simple => Ok(to_interval(rate, Interval::YEAR_365D)?.value()),
        Method::Compound => {
            let r = above_minus_one("the rate", rate.value())?;
            let n = periods_per_year(rate.interval());
            checked("the annual rate", libm::expm1(n * libm::log1p(r)))
        }
    }
}

/// Inverse of [`annualize`]: the per-`interval` rate whose annual rate is
/// `annual` (a decimal).
pub fn deannualize(annual: f64, method: Method, interval: Interval) -> Result<Rate, Error> {
    let annual = finite("the annual rate", annual)?;
    match method {
        Method::Simple => to_interval(Rate::new(annual, Interval::YEAR_365D)?, interval),
        Method::Compound => {
            let a = above_minus_one("the annual rate", annual)?;
            let n = periods_per_year(interval);
            Rate::new(
                checked("the rate", libm::expm1(libm::log1p(a) / n))?,
                interval,
            )
        }
    }
}

/// Compensated (Neumaier) sum: accurate even when terms differ in size.
pub(crate) fn sum(values: impl IntoIterator<Item = f64>) -> f64 {
    let (mut s, mut c) = (0.0f64, 0.0f64);
    for v in values {
        let t = s + v;
        c += if s.abs() >= v.abs() {
            (s - t) + v
        } else {
            (v - t) + s
        };
        s = t;
    }
    s + c
}

/// Realized annual rate of a history of consecutive funding rates, each paid
/// once over its own interval. Rates may use different intervals.
///
/// Simple: `Σ rᵢ × year / Σ intervalᵢ`. Compound: `Π (1 + rᵢ)^(year / Σ intervalᵢ) − 1`.
/// Fails with `invalid_argument` if `rates` is empty.
pub fn annualize_history(rates: &[Rate], method: Method) -> Result<f64, Error> {
    if rates.is_empty() {
        return Err(invalid("annualize_history needs at least one rate"));
    }
    let total_ms: u128 = rates.iter().map(|r| u128::from(r.interval().as_ms())).sum();
    #[allow(clippy::cast_precision_loss)]
    let years = total_ms as f64 / Interval::YEAR_365D.as_ms() as f64;
    match method {
        Method::Simple => checked(
            "the annual rate",
            sum(rates.iter().map(|r| r.value())) / years,
        ),
        Method::Compound => {
            let mut logs = Vec::with_capacity(rates.len());
            for r in rates {
                logs.push(libm::log1p(above_minus_one("every rate", r.value())?));
            }
            checked("the annual rate", libm::expm1(sum(logs) / years))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ErrorCode;

    fn r(v: f64, i: &str) -> Rate {
        Rate::new(v, Interval::parse(i).unwrap()).unwrap()
    }

    fn close(a: f64, b: f64) -> bool {
        (a - b).abs() <= 1e-12 * b.abs().max(1e-300)
    }

    #[test]
    fn simple() {
        assert!(close(
            annualize(r(0.0001, "1h"), Method::Simple).unwrap(),
            0.876
        ));
        assert!(close(
            annualize(r(0.0001, "8h"), Method::Simple).unwrap(),
            0.1095
        ));
    }

    #[test]
    fn compound() {
        // (1.0001)^8760 - 1
        let want = 1.0001f64.powi(8760) - 1.0;
        let got = annualize(r(0.0001, "1h"), Method::Compound).unwrap();
        assert!((got - want).abs() < 1e-12, "{got} vs {want}");
        assert!(got > 0.876);
        assert_eq!(annualize(r(0.0, "1h"), Method::Compound).unwrap(), 0.0);
        assert!(annualize(r(-0.0001, "1h"), Method::Compound).unwrap() < 0.0);
        assert_eq!(
            annualize(r(-1.0, "1h"), Method::Compound)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
        assert_eq!(
            annualize(r(1.0, "1h"), Method::Compound)
                .unwrap_err()
                .code(),
            ErrorCode::Overflow
        );
    }

    #[test]
    fn deannualize_inverts() {
        for m in [Method::Simple, Method::Compound] {
            let a = annualize(r(0.0001, "1h"), m).unwrap();
            let back = deannualize(a, m, Interval::HOUR).unwrap();
            assert!(close(back.value(), 0.0001), "{m:?} {}", back.value());
            assert_eq!(back.interval(), Interval::HOUR);
        }
        assert_eq!(
            deannualize(-1.0, Method::Compound, Interval::HOUR)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
        assert_eq!(
            deannualize(f64::NAN, Method::Simple, Interval::HOUR)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
        // A year at -50% compounds back to the per-year rate itself.
        let y = deannualize(-0.5, Method::Compound, Interval::YEAR_365D).unwrap();
        assert!(close(y.value(), -0.5));
    }

    #[test]
    fn history() {
        // Three hours at 1bp + one 8h period at 8bp: 11bp over 11h = 1bp/h.
        let h = [
            r(0.0001, "1h"),
            r(0.0001, "1h"),
            r(0.0001, "1h"),
            r(0.0008, "8h"),
        ];
        assert!(close(annualize_history(&h, Method::Simple).unwrap(), 0.876));
        let c = annualize_history(&h, Method::Compound).unwrap();
        let want = (1.0001f64.powi(3) * 1.0008).powf(8760.0 / 11.0) - 1.0;
        assert!((c - want).abs() < 1e-12, "{c} vs {want}");
        assert_eq!(
            annualize_history(&[], Method::Simple).unwrap_err().code(),
            ErrorCode::InvalidArgument
        );
        assert_eq!(
            annualize_history(&[r(-1.0, "1h")], Method::Compound)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
        assert_eq!(
            annualize_history(&[r(1e300, "1ms")], Method::Simple)
                .unwrap_err()
                .code(),
            ErrorCode::Overflow
        );
    }

    #[test]
    fn parse_methods() {
        assert_eq!(Method::parse("simple").unwrap(), Method::Simple);
        assert_eq!(Method::parse("compound").unwrap(), Method::Compound);
        assert!(Method::parse("APR").is_err());
    }

    #[test]
    fn neumaier_sum() {
        assert_eq!(sum([1e16, 1.0, -1e16]), 1.0);
        assert_eq!(sum([1.0, 1e16, -1e16]), 1.0);
        assert_eq!(sum([]), 0.0);
    }
}
