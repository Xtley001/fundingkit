//! Carry: what a funding position earns after costs.
//!
//! Positive funding means longs pay shorts, so **cash-and-carry** (short perp,
//! long spot) earns the perp's rate as-is, and a **perp/perp** trade earns
//! [`spread`]`(short_leg, long_leg)`.

mod curve;
pub use curve::{
    basis_point, carry_curve, carry_json, convert_rate, funding_point, implied_rate, rate_point,
    CurveInput,
};
pub use fundingkit_schema::{CarryPoint, CarrySource, Compounding, FuturesQuote, RateQuote};

use crate::error::Error;
use crate::interval::Interval;
use crate::rate::{to_interval, Rate};
use crate::units::{checked, finite, invalid};

/// Hours of holding until funding earned at `rate` pays back `cost` (a
/// decimal of notional, e.g. from [`round_trip_cost`](crate::round_trip_cost)).
///
/// Returns `Some(0.0)` if `cost <= 0`, and `None` if the rate never pays it
/// back (rate ≤ 0, or more hours than an `f64` holds).
pub fn breakeven_hours(rate: Rate, cost: f64) -> Result<Option<f64>, Error> {
    let cost = finite("cost", cost)?;
    let v = rate.value();
    if cost <= 0.0 {
        return Ok(Some(0.0));
    }
    if v <= 0.0 {
        return Ok(None);
    }
    // Divide by the rate in its own interval, then scale: converting a tiny
    // rate to per-hour first can underflow it to zero.
    #[allow(clippy::cast_precision_loss)] // intervals are <= 2^53 - 1
    let hours_per_interval = rate.interval().as_ms() as f64 / Interval::HOUR.as_ms() as f64;
    let mut h = cost / v * hours_per_interval;
    if !h.is_finite() {
        // `cost / v` alone can overflow when the interval is under an hour.
        h = cost * hours_per_interval / v;
    }
    Ok(h.is_finite().then_some(h))
}

/// Carry of a position held for one period, in the units of `notional`.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Carry {
    /// Funding earned over the hold: `rate per hold × notional`.
    pub gross: f64,
    /// Trading costs: `cost × notional`.
    pub fees: f64,
    /// `gross − fees`.
    pub net: f64,
    /// Net return annualized by simple scaling (APR), as a decimal of notional.
    pub apr: f64,
}

/// Carry of holding `notional` for `hold` at a constant funding `rate`, paying
/// `cost` (decimal of notional) once.
///
/// Fails with `invalid_argument` if `notional` is negative or non-finite or
/// `cost` is non-finite, and with `overflow` if a result is not finite.
pub fn net_carry(rate: Rate, hold: Interval, cost: f64, notional: f64) -> Result<Carry, Error> {
    let cost = finite("cost", cost)?;
    if finite("notional", notional)? < 0.0 {
        return Err(invalid(format!("notional must be >= 0, got {notional}")));
    }
    let per_hold = to_interval(rate, hold)?.value();
    let gross = checked("gross carry", per_hold * notional)?;
    let fees = checked("fees", cost * notional)?;
    let net = checked("net carry", gross - fees)?;
    let net_rate = Rate::new(checked("net carry", per_hold - cost)?, hold)?;
    let apr = to_interval(net_rate, Interval::YEAR_365D)?.value();
    Ok(Carry {
        gross,
        fees,
        net,
        apr,
    })
}

/// Funding earned by a perp/perp trade: short `short_leg`, long `long_leg`.
///
/// Both rates are expressed per the shorter of their two intervals and
/// subtracted: `short − long`. Venues that settle on different schedules make
/// this an average, not a per-settlement amount.
pub fn spread(short_leg: Rate, long_leg: Rate) -> Result<Rate, Error> {
    let target = short_leg.interval().min(long_leg.interval());
    let s = to_interval(short_leg, target)?.value();
    let l = to_interval(long_leg, target)?.value();
    Rate::new(checked("the spread", s - l)?, target)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ErrorCode;

    fn r(v: f64, i: &str) -> Rate {
        Rate::new(v, Interval::parse(i).unwrap()).unwrap()
    }

    #[test]
    fn breakeven() {
        // 0.23% round trip at 1bp/h: 23 hours.
        let h = breakeven_hours(r(0.0001, "1h"), 0.0023).unwrap().unwrap();
        assert!((h - 23.0).abs() < 1e-12);
        // same rate quoted per 8h
        let h = breakeven_hours(r(0.0008, "8h"), 0.0023).unwrap().unwrap();
        assert!((h - 23.0).abs() < 1e-12);
        assert_eq!(breakeven_hours(r(0.0001, "1h"), 0.0).unwrap(), Some(0.0));
        assert_eq!(breakeven_hours(r(-0.0001, "1h"), -0.1).unwrap(), Some(0.0));
        assert_eq!(breakeven_hours(r(0.0, "1h"), 0.001).unwrap(), None);
        assert_eq!(breakeven_hours(r(-0.0001, "1h"), 0.001).unwrap(), None);
        assert_eq!(breakeven_hours(r(5e-324, "1h"), 1e300).unwrap(), None);
        // a subnormal rate per 4h must not underflow to "never"
        assert_eq!(breakeven_hours(r(5e-324, "4h"), 5e-324).unwrap(), Some(4.0));
        // cost / rate overflows, but the 1ms interval brings it back in range
        let h = breakeven_hours(r(1e-300, "1ms"), 1e10).unwrap().unwrap();
        assert!((h / (1e10 / 3_600_000.0 / 1e-300) - 1.0).abs() < 1e-12);
        assert_eq!(
            breakeven_hours(r(0.0001, "1h"), f64::NAN)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
    }

    #[test]
    fn carry() {
        // $10,000 for 72h at 1bp/h, 0.23% costs: 72 - 23 = 49bp net.
        let c = net_carry(
            r(0.0001, "1h"),
            Interval::parse("72h").unwrap(),
            0.0023,
            10_000.0,
        )
        .unwrap();
        assert!((c.gross - 72.0).abs() < 1e-9);
        assert!((c.fees - 23.0).abs() < 1e-9);
        assert!((c.net - 49.0).abs() < 1e-9);
        // 49bp per 72h × (8760 / 72) = 0.5961666…
        assert!((c.apr - 0.0049 * 8760.0 / 72.0).abs() < 1e-12);
        let z = net_carry(r(0.0001, "1h"), Interval::HOUR, 0.0, 0.0).unwrap();
        assert_eq!((z.gross, z.fees, z.net), (0.0, 0.0, 0.0));
        assert!((z.apr - 0.876).abs() < 1e-12);
        for (cost, notional) in [(0.0, -1.0), (0.0, f64::NAN), (f64::INFINITY, 1.0)] {
            assert_eq!(
                net_carry(r(0.0001, "1h"), Interval::HOUR, cost, notional)
                    .unwrap_err()
                    .code(),
                ErrorCode::InvalidArgument
            );
        }
        let big = net_carry(r(1e300, "1h"), Interval::HOUR, 0.0, 1e300);
        assert_eq!(big.unwrap_err().code(), ErrorCode::Overflow);
        let big = net_carry(r(1.0, "1h"), Interval::HOUR, -1.7e308, 2.0);
        assert_eq!(big.unwrap_err().code(), ErrorCode::Overflow);
    }

    #[test]
    fn spreads() {
        // Short Binance at 1bp/8h, long HL at -0.5bp/h → per 1h: 0.125bp + 0.5bp.
        let s = spread(r(0.0001, "8h"), r(-0.00005, "1h")).unwrap();
        assert_eq!(s.interval(), Interval::HOUR);
        assert!((s.value() - 0.0000625).abs() < 1e-18);
        let s = spread(r(0.0003, "8h"), r(0.0001, "8h")).unwrap();
        assert_eq!(s.interval(), Interval::EIGHT_HOURS);
        assert!((s.value() - 0.0002).abs() < 1e-18);
        let s = spread(r(0.0001, "1h"), r(0.0008, "8h")).unwrap();
        assert_eq!(s.value(), 0.0);
        assert_eq!(
            spread(r(1.7e308, "1h"), r(-1.7e308, "1h"))
                .unwrap_err()
                .code(),
            ErrorCode::Overflow
        );
    }
}
