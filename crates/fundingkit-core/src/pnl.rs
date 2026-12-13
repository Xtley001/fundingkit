//! P&L attribution of a hedged position, equity curves and performance metrics.
//!
//! A hedged position is a perp leg and a hedge leg (spot, or a perp on another
//! venue). Its P&L splits into six parts that **sum to the total**:
//!
//! | part | meaning |
//! |---|---|
//! | `funding` | funding received (+) or paid (−), as given |
//! | `fees` | −fees paid (a rebate is a negative fee, so a positive part) |
//! | `basis` | the matched (hedged) quantity × the change in hedge price − perp price |
//! | `price_perp` | the perp's unmatched quantity × its reference price change |
//! | `price_hedge` | the hedge's unmatched quantity × its reference price change |
//! | `slippage` | Σ legs quantity × ((exit fill − exit ref) − (entry fill − entry ref)) |
//!
//! Prices are split into a **reference** (mark or mid at the decision) and the
//! **fill**. Price and basis use references; slippage is everything the fills
//! added. With no references given, references equal fills and slippage is 0.
//!
//! The decomposition is an exact identity in real arithmetic:
//! `Σ parts = funding − fees + Σ legs quantity × (exit fill − entry fill)`
//! (the cash P&L); `oracle/` checks it with `Fraction`. In `f64` the `total`
//! field is **defined** as the left-to-right sum `funding + fees + basis +
//! price_perp + price_hedge + slippage`, so the parts sum to it bit-for-bit in
//! every runtime; it is within rounding of the cash P&L.
//!
//! Equity curves reuse [`backtest::EquityPoint`](crate::backtest::EquityPoint),
//! so a backtest ledger's `equity_curve` feeds the metrics directly.

use crate::backtest::{EquityPoint, Ledger, Position};
use crate::margin::Usd;
use crate::stats::drawdown;
use crate::units::{checked, finite, invalid};
use crate::{Error, Interval};
use serde::{Deserialize, Serialize};

/// One leg. `quantity` is signed in base units: positive long, negative short.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Leg {
    pub quantity: f64,
    /// Average entry fill price.
    pub entry_price: f64,
    /// Average exit fill price (or the current mark for an open position).
    pub exit_price: f64,
    /// Reference price at entry (mark or mid when the order was sent). Defaults to `entry_price`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub entry_reference: Option<f64>,
    /// Reference price at exit. Defaults to `exit_price`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub exit_reference: Option<f64>,
}

/// A perp leg, its hedge, the funding it received and the fees it paid.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct HedgedPosition {
    pub perp: Leg,
    pub hedge: Leg,
    /// Net funding received over the hold, quote currency (negative = paid).
    pub funding: f64,
    /// Total fees paid on both legs, quote currency (negative = net rebate).
    pub fees: f64,
}

/// The parts of a position's P&L, quote currency. See the module docs.
/// A part that is zero is always `+0.0`, never `−0.0`.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Attribution {
    pub funding: f64,
    pub fees: f64,
    pub basis: f64,
    pub price_perp: f64,
    pub price_hedge: f64,
    pub slippage: f64,
    /// `funding + fees + basis + price_perp + price_hedge + slippage`, in that order.
    pub total: f64,
}

impl Attribution {
    fn from_parts(
        funding: f64,
        fees: f64,
        basis: f64,
        price_perp: f64,
        price_hedge: f64,
        slippage: f64,
    ) -> Result<Self, Error> {
        // `x + 0.0` turns −0 into +0 and leaves every other value unchanged, so a
        // zero part has one representation in every runtime (JSON drops −0 in JS).
        let (funding, fees, basis) = (funding + 0.0, fees + 0.0, basis + 0.0);
        let (price_perp, price_hedge, slippage) =
            (price_perp + 0.0, price_hedge + 0.0, slippage + 0.0);
        let total = checked(
            "total P&L",
            funding + fees + basis + price_perp + price_hedge + slippage + 0.0,
        )?;
        Ok(Self {
            funding,
            fees,
            basis,
            price_perp,
            price_hedge,
            slippage,
            total,
        })
    }
}

/// Attribution of each position and of the whole ledger.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct LedgerAttribution {
    pub positions: Vec<Attribution>,
    /// Each part summed over positions in ledger order; `total` is again the
    /// ordered sum of these parts (so it can differ from Σ position totals by rounding).
    pub total: Attribution,
}

fn price(what: &str, v: f64) -> Result<f64, Error> {
    if v.is_finite() && v > 0.0 {
        Ok(v)
    } else {
        Err(invalid(format!(
            "{what} must be a positive finite price, got {v}"
        )))
    }
}

struct Checked {
    q: f64,
    fill: (f64, f64),
    reference: (f64, f64),
}

fn leg(name: &str, l: &Leg) -> Result<Checked, Error> {
    let q = finite(&format!("{name} quantity"), l.quantity)?;
    let fill = (
        price(&format!("{name} entry price"), l.entry_price)?,
        price(&format!("{name} exit price"), l.exit_price)?,
    );
    let reference = (
        price(
            &format!("{name} entry reference"),
            l.entry_reference.unwrap_or(fill.0),
        )?,
        price(
            &format!("{name} exit reference"),
            l.exit_reference.unwrap_or(fill.1),
        )?,
    );
    Ok(Checked { q, fill, reference })
}

/// Split a hedged position's P&L into funding, fees, basis, per-leg price and
/// slippage.
///
/// The legs are matched when they point in opposite directions: the matched
/// quantity is `min(|perp|, |hedge|)`, and it earns the **basis** (the hedge's
/// reference move minus the perp's). The rest of each leg is unhedged and earns
/// its own **price** move. Legs in the same direction match nothing.
///
/// Worked example (`tests/pnl.rs`): long 2 spot filled 100.5 → 109.5 (refs
/// 100 → 110), short 1.5 perp filled 100.75 → 110.25 (refs 101 → 110),
/// funding +3, fees 1.25. Matched 1.5: basis = 1.5 × (10 − 9) = 1.5; spot
/// unmatched 0.5 × 10 = 5; slippage = 2 × (−0.5 − 0.5) − 1.5 × (0.25 + 0.25) =
/// −2.75; total = 3 − 1.25 + 1.5 + 0 + 5 − 2.75 = 5.5, which is the cash P&L
/// 2 × 9 − 1.5 × 9.5 + 3 − 1.25.
///
/// Fails with `invalid_argument` on a non-finite quantity, funding or fee, or
/// a price that is not positive and finite; with `overflow` if a part is not finite.
pub fn attribute(position: &HedgedPosition) -> Result<Attribution, Error> {
    let perp = leg("perp", &position.perp)?;
    let hedge = leg("hedge", &position.hedge)?;
    let funding = finite("funding", position.funding)?;
    let fees = -finite("fees", position.fees)?;
    let dp = checked("perp move", perp.reference.1 - perp.reference.0)?;
    let dh = checked("hedge move", hedge.reference.1 - hedge.reference.0)?;
    // Matched quantity, signed like the hedge leg.
    let (s, m) = if perp.q * hedge.q < 0.0 {
        (hedge.q.signum(), perp.q.abs().min(hedge.q.abs()))
    } else {
        (1.0, 0.0)
    };
    let basis = checked("basis", s * (m * (dh - dp)))?;
    let price_perp = checked("perp price P&L", (perp.q + s * m) * dp)?;
    let price_hedge = checked("hedge price P&L", (hedge.q - s * m) * dh)?;
    let slip = |l: &Checked| l.q * ((l.fill.1 - l.reference.1) - (l.fill.0 - l.reference.0));
    let slippage = checked("slippage", slip(&perp) + slip(&hedge))?;
    Attribution::from_parts(funding, fees, basis, price_perp, price_hedge, slippage)
}

impl From<&Position> for HedgedPosition {
    /// A backtest position: short `quantity` perp at the mark, long `quantity`
    /// spot, fills at the recorded prices (the backtest has no slippage model).
    fn from(p: &Position) -> Self {
        let fill = |entry, exit, quantity| Leg {
            quantity,
            entry_price: entry,
            exit_price: exit,
            entry_reference: None,
            exit_reference: None,
        };
        Self {
            perp: fill(p.entry_mark, p.exit_mark, -p.quantity),
            hedge: fill(p.entry_spot, p.exit_spot, p.quantity),
            funding: p.funding,
            fees: -p.fees,
        }
    }
}

/// Attribute every closed position of a backtest ledger, and their sum.
///
/// For a backtest position the parts reproduce the ledger bit-for-bit:
/// `funding`, `fees` and `basis` are the ledger's, price and slippage are 0,
/// and `total` is its `net`.
pub fn attribute_ledger(ledger: &Ledger) -> Result<LedgerAttribution, Error> {
    let positions = ledger
        .positions
        .iter()
        .map(|p| attribute(&p.into()))
        .collect::<Result<Vec<_>, _>>()?;
    let sum = |part: fn(&Attribution) -> f64| {
        checked(
            "ledger total",
            positions.iter().map(part).fold(0.0, |acc, x| acc + x),
        )
    };
    let total = Attribution::from_parts(
        sum(|a| a.funding)?,
        sum(|a| a.fees)?,
        sum(|a| a.basis)?,
        sum(|a| a.price_perp)?,
        sum(|a| a.price_hedge)?,
        sum(|a| a.slippage)?,
    )?;
    Ok(LedgerAttribution { positions, total })
}

/// A cash flow (realized P&L) at a time, quote currency.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Flow {
    pub timestamp: i64,
    pub amount: f64,
}

/// Equity after each flow, starting from `initial` at `start` (UTC ms).
///
/// One point per distinct timestamp (flows at the same time are combined),
/// beginning with `(start, initial)` unless the first flow is at `start`.
/// Flows must be in non-decreasing time order, at or after `start`.
pub fn equity_curve(initial: f64, start: i64, flows: &[Flow]) -> Result<Vec<EquityPoint>, Error> {
    let mut equity = finite("initial equity", initial)? + 0.0; // no −0 (see `Attribution`)
    let mut curve = vec![EquityPoint {
        timestamp: start,
        equity,
    }];
    for f in flows {
        let last = curve.last_mut().expect("curve starts non-empty");
        if f.timestamp < last.timestamp {
            return Err(invalid("flows must be in time order, at or after start"));
        }
        equity = checked("equity", equity + finite("flow amount", f.amount)?)?;
        if f.timestamp == last.timestamp {
            last.equity = equity;
        } else {
            curve.push(EquityPoint {
                timestamp: f.timestamp,
                equity,
            });
        }
    }
    Ok(curve)
}

fn positive(curve: &[EquityPoint]) -> Result<(), Error> {
    for (i, p) in curve.iter().enumerate() {
        if !(p.equity.is_finite() && p.equity > 0.0) {
            return Err(invalid(format!(
                "equity must be positive and finite, got {} at point {i}",
                p.equity
            )));
        }
        if i > 0 && p.timestamp < curve[i - 1].timestamp {
            return Err(invalid("equity curve must be in time order"));
        }
    }
    Ok(())
}

/// Annualized Sharpe ratio of the curve's point-to-point simple returns.
///
/// Conventions: returns `rᵢ = equityᵢ / equityᵢ₋₁ − 1`; zero risk-free rate;
/// **sample** standard deviation (n − 1); annualized by `× √periods_per_year`
/// (e.g. 8760 for hourly points, 1095 for 8-hour settlements, 365 for daily).
/// Points are treated as equally spaced; the timestamps are not used.
///
/// `None` with fewer than two returns or zero variance. Fails with
/// `invalid_argument` if `periods_per_year` is not positive and finite or any
/// equity is not positive and finite.
pub fn sharpe(curve: &[EquityPoint], periods_per_year: f64) -> Result<Option<f64>, Error> {
    if !(periods_per_year.is_finite() && periods_per_year > 0.0) {
        return Err(invalid("periods per year must be positive and finite"));
    }
    positive(curve)?;
    if curve.len() < 3 {
        return Ok(None);
    }
    // Welford, as in `stats::sharpe`.
    let (mut mean, mut m2) = (0.0, 0.0);
    for (i, w) in curve.windows(2).enumerate() {
        let r = w[1].equity / w[0].equity - 1.0;
        let delta = r - mean;
        #[allow(clippy::cast_precision_loss)]
        let n = (i + 1) as f64;
        mean += delta / n;
        m2 += delta * (r - mean);
    }
    if m2 == 0.0 {
        return Ok(None);
    }
    #[allow(clippy::cast_precision_loss)]
    let sd = libm::sqrt(m2 / (curve.len() - 2) as f64);
    checked("Sharpe", mean / sd * libm::sqrt(periods_per_year)).map(Some)
}

/// Compound annual growth rate from the first to the last point.
///
/// Conventions: ACT/365 — years = (last − first timestamp) / 365 days;
/// `CAGR = (last / first)^(1 / years) − 1`. `None` with fewer than two points
/// or zero elapsed time. Fails with `invalid_argument` if any equity is not
/// positive and finite (growth through zero is undefined).
pub fn cagr(curve: &[EquityPoint]) -> Result<Option<f64>, Error> {
    positive(curve)?;
    let (Some(first), Some(last)) = (curve.first(), curve.last()) else {
        return Ok(None);
    };
    let elapsed = last.timestamp.abs_diff(first.timestamp);
    if elapsed == 0 {
        return Ok(None);
    }
    #[allow(clippy::cast_precision_loss)]
    let years = elapsed as f64 / Interval::YEAR_365D.as_ms() as f64;
    checked(
        "CAGR",
        libm::expm1(libm::log(last.equity / first.equity) / years),
    )
    .map(Some)
}

/// Largest fall from a running peak, as a fraction of that peak, measured on
/// **equity** (not on returns): `max over t of 1 − equityₜ / max(equity₀..ₜ)`.
/// `0.25` is a 25% drawdown. Same function as [`stats::drawdown`](crate::stats::drawdown).
///
/// Fails with `invalid_argument` on an empty curve or a non-positive first point.
pub fn max_drawdown(curve: &[EquityPoint]) -> Result<f64, Error> {
    let equity = curve
        .iter()
        .map(|p| Usd::new(p.equity))
        .collect::<Result<Vec<_>, _>>()?;
    Ok(drawdown(&equity)?.value())
}

/// Sharpe, CAGR and max drawdown of one curve.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Metrics {
    pub sharpe: Option<f64>,
    pub cagr: Option<f64>,
    pub max_drawdown: f64,
}

pub fn metrics(curve: &[EquityPoint], periods_per_year: f64) -> Result<Metrics, Error> {
    Ok(Metrics {
        sharpe: sharpe(curve, periods_per_year)?,
        cagr: cagr(curve)?,
        max_drawdown: max_drawdown(curve)?,
    })
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct CurveInput {
    initial: f64,
    start: i64,
    flows: Vec<Flow>,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct MetricsInput {
    curve: Vec<EquityPoint>,
    periods_per_year: f64,
}

fn parse<'a, T: Deserialize<'a>>(input: &'a str) -> Result<T, Error> {
    serde_json::from_str(input).map_err(|e| invalid(e.to_string()))
}
fn emit<T: Serialize>(v: &T) -> Result<String, Error> {
    serde_json::to_string(v).map_err(|e| invalid(e.to_string()))
}

/// JSON entry point used by the Python, Node and WASM bindings.
///
/// `function` is one of `attribute` (a [`HedgedPosition`]), `attribute_ledger`
/// (a backtest [`Ledger`]), `equity_curve` (`{initial, start, flows}`) or
/// `metrics` (`{curve, periodsPerYear}`). Output is canonical JSON with
/// camelCase fields.
pub fn pnl_json(function: &str, input: &str) -> Result<String, Error> {
    match function {
        "attribute" => emit(&attribute(&parse(input)?)?),
        "attribute_ledger" => emit(&attribute_ledger(&parse(input)?)?),
        "equity_curve" => {
            let c: CurveInput = parse(input)?;
            emit(&equity_curve(c.initial, c.start, &c.flows)?)
        }
        "metrics" => {
            let m: MetricsInput = parse(input)?;
            emit(&metrics(&m.curve, m.periods_per_year)?)
        }
        other => Err(invalid(format!("unknown pnl function {other:?}"))),
    }
}
