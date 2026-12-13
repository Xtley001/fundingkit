//! The carry curve: annual rates over tenor from perp funding, dated-futures
//! basis, lending/borrow rates and staking yield.
//!
//! Every rate is annual, **ACT/365** (a year is 365 days of 86,400,000 ms), and
//! carries its compounding basis ([`Compounding`]): over `t` years a rate `r`
//! grows 1 to `1 + r·t` (simple), `(1 + r)^t` (compound, once a year) or
//! `e^(r·t)` (continuous). Conversions keep the growth over the tenor fixed.

use crate::units::{checked, finite, invalid};
use crate::{annualize, Error, Interval, Method, Rate};
use fundingkit_schema::{
    CarryPoint, CarrySource, Compounding, FundingRate, FuturesQuote, RateQuote,
};
use serde::{Deserialize, Serialize};

#[allow(clippy::cast_precision_loss)] // tenors are <= 2^53 - 1 ms in practice
fn years(tenor_ms: u64) -> Result<f64, Error> {
    if tenor_ms == 0 {
        return Err(invalid("tenor must be positive"));
    }
    Ok(tenor_ms as f64 / Interval::YEAR_365D.as_ms() as f64)
}

/// ln(growth) of `rate` over `t` years.
fn log_growth(rate: f64, from: Compounding, t: f64) -> Result<f64, Error> {
    let r = finite("rate", rate)?;
    let g = match from {
        Compounding::Simple => r * t,
        Compounding::Compound => r,
        Compounding::Continuous => return checked("log growth", r * t),
    };
    if g <= -1.0 {
        return Err(invalid(format!(
            "a {from:?} rate of {r} loses 100% or more over the tenor; it has no other basis"
        )));
    }
    let l = libm::log1p(g);
    checked(
        "log growth",
        if from == Compounding::Compound {
            l * t
        } else {
            l
        },
    )
}

/// The annual rate on `to` basis whose growth over `t` years is `e^l`.
fn from_log_growth(l: f64, to: Compounding, t: f64) -> Result<f64, Error> {
    checked(
        "annual rate",
        match to {
            Compounding::Simple => libm::expm1(l) / t,
            Compounding::Compound => libm::expm1(l / t),
            Compounding::Continuous => l / t,
        },
    )
}

/// Restate an annual `rate` quoted on `from` as the rate on `to` with the same
/// growth over `tenor_ms`. Returns `rate` unchanged when `from == to`.
///
/// Fails with `invalid_argument` if `tenor_ms` is 0, `rate` is not finite, or
/// the rate loses 100% or more over the tenor (no compounded equivalent).
pub fn convert_rate(
    rate: f64,
    from: Compounding,
    to: Compounding,
    tenor_ms: u64,
) -> Result<f64, Error> {
    let t = years(tenor_ms)?;
    let r = finite("rate", rate)?;
    if from == to {
        return Ok(r);
    }
    from_log_growth(log_growth(r, from, t)?, to, t)
}

/// Annualized rate implied by a dated future's basis: growth `future / spot`
/// over `tenor_ms` to expiry, ACT/365.
///
/// Simple: `(F/S − 1) × 365d/τ`. Compound: `(F/S)^(365d/τ) − 1`. Continuous:
/// `ln(F/S) × 365d/τ`. Worked example: spot 100, future 101, 91 days →
/// 4.0110% simple, 4.0718% compound, 3.9911% continuous.
///
/// The same formula serves linear and inverse (coin-margined) contracts: both
/// quote the future and spot in quote currency per coin.
/// Fails with `invalid_argument` if a price is not positive and finite or the tenor is 0.
pub fn implied_rate(
    spot: f64,
    future: f64,
    tenor_ms: u64,
    compounding: Compounding,
) -> Result<f64, Error> {
    for (what, p) in [("spot", spot), ("future", future)] {
        if !(p.is_finite() && p > 0.0) {
            return Err(invalid(format!(
                "{what} price must be positive and finite, got {p}"
            )));
        }
    }
    let t = years(tenor_ms)?;
    let x = (future - spot) / spot;
    checked(
        "implied rate",
        match compounding {
            Compounding::Simple => x / t,
            Compounding::Compound => libm::expm1(libm::log1p(x) / t),
            Compounding::Continuous => libm::log1p(x) / t,
        },
    )
}

/// A funding observation as a curve point. The per-interval rate goes through
/// the core: simple is [`annualize`]`(rate, Simple)` (APR), compound is
/// `annualize(rate, Compound)` (APY, reinvested each interval), continuous is
/// `ln(1 + r) × 365d/interval`. Tenor is the funding interval: the rate is
/// locked until the next settlement.
pub fn funding_point(row: &FundingRate, compounding: Compounding) -> Result<CarryPoint, Error> {
    let rate = Rate::new(row.rate, Interval::from_ms(row.interval_ms)?)?;
    let annual = match compounding {
        Compounding::Simple => annualize(rate, Method::Simple)?,
        Compounding::Compound => annualize(rate, Method::Compound)?,
        Compounding::Continuous => {
            let t = years(row.interval_ms)?;
            from_log_growth(
                log_growth(rate.value(), Compounding::Compound, 1.0)?,
                compounding,
                t,
            )?
        }
    };
    Ok(CarryPoint {
        source: CarrySource::Funding,
        venue: row.venue.clone(),
        symbol: row.symbol.clone(),
        tenor_ms: row.interval_ms,
        rate: annual,
        compounding,
        timestamp: row.timestamp,
        expiry: None,
    })
}

/// A dated future as a curve point: [`implied_rate`] of its price over its
/// index, tenor = expiry − observation time. Fails with `invalid_argument` if
/// the contract has expired at `timestamp`.
pub fn basis_point(q: &FuturesQuote, compounding: Compounding) -> Result<CarryPoint, Error> {
    let tenor = u64::try_from(q.expiry - q.timestamp)
        .ok()
        .filter(|t| *t > 0)
        .ok_or_else(|| invalid(format!("{} expired at {}", q.symbol, q.expiry)))?;
    Ok(CarryPoint {
        source: CarrySource::Basis,
        venue: q.venue.clone(),
        symbol: q.symbol.clone(),
        tenor_ms: tenor,
        rate: implied_rate(q.index_price, q.price, tenor, compounding)?,
        compounding,
        timestamp: q.timestamp,
        expiry: Some(q.expiry),
    })
}

/// A lending, borrow or staking quote restated on `compounding`.
pub fn rate_point(q: &RateQuote, compounding: Compounding) -> Result<CarryPoint, Error> {
    if matches!(q.source, CarrySource::Funding | CarrySource::Basis) {
        return Err(invalid("rate quotes are lending, borrow or staking"));
    }
    Ok(CarryPoint {
        source: q.source,
        venue: q.venue.clone(),
        symbol: q.asset.clone(),
        tenor_ms: q.tenor_ms,
        rate: convert_rate(q.rate, q.compounding, compounding, q.tenor_ms)?,
        compounding,
        timestamp: q.timestamp,
        expiry: None,
    })
}

/// Everything a curve is built from, and the basis to state it on.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct CurveInput {
    #[serde(default)]
    pub funding: Vec<FundingRate>,
    #[serde(default)]
    pub futures: Vec<FuturesQuote>,
    #[serde(default)]
    pub rates: Vec<RateQuote>,
    pub compounding: Compounding,
}

fn source_rank(s: CarrySource) -> u8 {
    match s {
        CarrySource::Funding => 0,
        CarrySource::Basis => 1,
        CarrySource::Lending => 2,
        CarrySource::Borrow => 3,
        CarrySource::Staking => 4,
    }
}

/// All inputs as points on one compounding basis, sorted by tenor, then source
/// (funding, basis, lending, borrow, staking), venue and symbol. Any invalid
/// input (expired future, bad price, rate that cannot be restated) fails the
/// whole curve with `invalid_argument` rather than being dropped.
pub fn carry_curve(input: &CurveInput) -> Result<Vec<CarryPoint>, Error> {
    let c = input.compounding;
    let mut points =
        Vec::with_capacity(input.funding.len() + input.futures.len() + input.rates.len());
    for r in &input.funding {
        points.push(funding_point(r, c)?);
    }
    for q in &input.futures {
        points.push(basis_point(q, c)?);
    }
    for q in &input.rates {
        points.push(rate_point(q, c)?);
    }
    points.sort_by(|a, b| {
        (a.tenor_ms, source_rank(a.source), &a.venue, &a.symbol)
            .cmp(&(b.tenor_ms, source_rank(b.source), &b.venue, &b.symbol))
            .then(a.timestamp.cmp(&b.timestamp))
    });
    Ok(points)
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct ImpliedInput {
    spot: f64,
    future: f64,
    tenor_ms: u64,
    compounding: Compounding,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct ConvertInput {
    rate: f64,
    from: Compounding,
    to: Compounding,
    tenor_ms: u64,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct PointInput<T> {
    quote: T,
    compounding: Compounding,
}
#[derive(Serialize)]
struct Value {
    rate: f64,
}

fn parse<'a, T: Deserialize<'a>>(input: &'a str) -> Result<T, Error> {
    serde_json::from_str(input).map_err(|e| invalid(e.to_string()))
}
fn emit<T: Serialize>(v: &T) -> Result<String, Error> {
    serde_json::to_string(v).map_err(|e| invalid(e.to_string()))
}

/// JSON entry point used by the Python, Node and WASM bindings. `name` is
/// `implied_rate` (`{spot, future, tenorMs, compounding}` → `{rate}`),
/// `convert_rate` (`{rate, from, to, tenorMs}` → `{rate}`), `funding_point`,
/// `basis_point`, `rate_point` (`{quote, compounding}` → a `CarryPoint`) or
/// `curve` (a [`CurveInput`] → `CarryPoint[]`).
pub fn carry_json(name: &str, input: &str) -> Result<String, Error> {
    match name {
        "implied_rate" => {
            let a: ImpliedInput = parse(input)?;
            emit(&Value {
                rate: implied_rate(a.spot, a.future, a.tenor_ms, a.compounding)?,
            })
        }
        "convert_rate" => {
            let a: ConvertInput = parse(input)?;
            emit(&Value {
                rate: convert_rate(a.rate, a.from, a.to, a.tenor_ms)?,
            })
        }
        "funding_point" => {
            let a: PointInput<FundingRate> = parse(input)?;
            emit(&funding_point(&a.quote, a.compounding)?)
        }
        "basis_point" => {
            let a: PointInput<FuturesQuote> = parse(input)?;
            emit(&basis_point(&a.quote, a.compounding)?)
        }
        "rate_point" => {
            let a: PointInput<RateQuote> = parse(input)?;
            emit(&rate_point(&a.quote, a.compounding)?)
        }
        "curve" => emit(&carry_curve(&parse(input)?)?),
        other => Err(invalid(format!("unknown carry function {other:?}"))),
    }
}
