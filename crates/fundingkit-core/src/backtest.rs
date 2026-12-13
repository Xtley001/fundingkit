//! Event-driven replay of a short linear perp and equal-quantity long spot.
use crate::{
    round_trip_cost, to_interval,
    units::{checked, invalid},
    Bps, Error, Fees, Interval, Rate,
};
use fundingkit_schema::{Fees as FeeSchedule, FundingRate};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Strategy {
    pub venue: String,
    pub symbol: String,
    pub entry_per_hour: f64,
    pub exit_per_hour: f64,
    pub max_hold_ms: u64,
    pub cooldown_ms: u64,
    pub initial_equity: f64,
    pub quantity: f64,
    pub fees: FeeSchedule,
    pub maker_fraction: f64,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct PricePoint {
    pub timestamp: i64,
    pub spot_price: f64,
    pub perp_mark: Option<f64>,
}
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Replay {
    pub rows: Vec<FundingRate>,
    pub prices: Vec<PricePoint>,
    pub strategy: Strategy,
}
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Position {
    pub opened_at: i64,
    pub closed_at: i64,
    pub quantity: f64,
    pub entry_mark: f64,
    pub entry_spot: f64,
    pub exit_mark: f64,
    pub exit_spot: f64,
    pub funding: f64,
    pub fees: f64,
    pub basis: f64,
    pub net: f64,
    #[serde(deserialize_with = "reason")]
    pub reason: Reason,
}
/// Why a position closed: `"threshold"`, `"hold"` or `"end"`. (An alias, so
/// serde does not treat the field as borrowed from the input.)
pub type Reason = &'static str;
/// Read a ledger's exit reason back into the static strings `run` writes.
fn reason<'de, D: serde::Deserializer<'de>>(d: D) -> Result<&'static str, D::Error> {
    let text = String::deserialize(d)?;
    ["threshold", "hold", "end"]
        .into_iter()
        .find(|r| *r == text)
        .ok_or_else(|| serde::de::Error::custom(format!("unknown exit reason {text:?}")))
}
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct EquityPoint {
    pub timestamp: i64,
    pub equity: f64,
}
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Ledger {
    pub positions: Vec<Position>,
    pub equity_curve: Vec<EquityPoint>,
}
struct Open {
    time: i64,
    mark: f64,
    spot: f64,
    funding: f64,
    fees: f64,
}

fn one_side(maker: f64, taker: f64, mix: f64) -> Result<f64, Error> {
    let fees = Fees::new(Bps::new(maker * 10000.0)?, Bps::new(taker * 10000.0)?);
    Ok(round_trip_cost(&[fees], mix)? / 2.0)
}

impl Replay {
    pub fn run(&self) -> Result<Ledger, Error> {
        let s = &self.strategy;
        let hour = Interval::from_ms(3_600_000)?;
        let entry = Rate::new(s.entry_per_hour, hour)?;
        let exit = Rate::new(s.exit_per_hour, hour)?;
        if exit.value() > entry.value()
            || s.max_hold_ms == 0
            || !(s.quantity.is_finite()
                && s.quantity > 0.0
                && s.initial_equity.is_finite()
                && s.initial_equity > 0.0)
        {
            return Err(invalid("invalid thresholds, duration, equity or quantity"));
        }
        let schedule = &s.fees;
        let perp_fee = one_side(schedule.maker_perp, schedule.taker_perp, s.maker_fraction)?;
        let spot_fee = one_side(
            schedule
                .maker_spot
                .ok_or_else(|| invalid("missing maker spot fee"))?,
            schedule
                .taker_spot
                .ok_or_else(|| invalid("missing taker spot fee"))?,
            s.maker_fraction,
        )?;
        let fill_fee = |mark: f64, spot: f64| {
            checked(
                "execution fee",
                s.quantity * (mark * perp_fee + spot * spot_fee),
            )
        };
        let mut quotes = BTreeMap::new();
        for quote in &self.prices {
            if quotes.insert(quote.timestamp, quote).is_some() {
                return Err(invalid("duplicate price timestamp"));
            }
        }
        let mut rows: Vec<_> = self
            .rows
            .iter()
            .filter(|r| r.venue == s.venue && r.symbol == s.symbol && r.predicted != Some(true))
            .collect();
        rows.sort_by_key(|r| r.timestamp);
        let mut ledger = Ledger {
            positions: vec![],
            equity_curve: Vec::with_capacity(rows.len()),
        };
        let mut open: Option<Open> = None;
        let mut realized = s.initial_equity;
        let mut last_exit = None;
        for (i, row) in rows.iter().enumerate() {
            let time = row.timestamp;
            if !(0..=9_007_199_254_740_991).contains(&time)
                || (i > 0 && time == rows[i - 1].timestamp)
            {
                return Err(invalid("duplicate or invalid settlement timestamp"));
            }
            let quote = quotes
                .get(&time)
                .ok_or_else(|| invalid(format!("missing prices at {time}")))?;
            let mark = quote
                .perp_mark
                .or(row.mark_price)
                .ok_or_else(|| invalid("missing perp mark"))?;
            let spot = quote.spot_price;
            if !(mark.is_finite() && mark > 0.0 && spot.is_finite() && spot > 0.0) {
                return Err(invalid("invalid execution price"));
            }
            let rate = Rate::new(row.rate, Interval::from_ms(row.interval_ms)?)?;
            let hourly = to_interval(rate, hour)?.value();
            let last = i + 1 == rows.len();
            let mut equity = realized;
            if let Some(p) = open.as_mut() {
                // Funding settles before the new observation can trigger an exit.
                p.funding = checked("funding", p.funding + s.quantity * mark * rate.value())?;
                let basis = checked("basis", s.quantity * ((spot - p.spot) - (mark - p.mark)))?;
                let reason = if hourly <= exit.value() {
                    Some("threshold")
                } else if time.abs_diff(p.time) >= s.max_hold_ms {
                    Some("hold")
                } else if last {
                    Some("end")
                } else {
                    None
                };
                if reason.is_some() {
                    p.fees = checked("fees", p.fees - fill_fee(mark, spot)?)?;
                }
                let net = checked("net P&L", p.funding + p.fees + basis)?;
                equity = checked("equity", realized + net)?;
                if let Some(reason) = reason {
                    ledger.positions.push(Position {
                        opened_at: p.time,
                        closed_at: time,
                        quantity: s.quantity,
                        entry_mark: p.mark,
                        entry_spot: p.spot,
                        exit_mark: mark,
                        exit_spot: spot,
                        funding: p.funding,
                        fees: p.fees,
                        basis,
                        net,
                        reason,
                    });
                    realized = equity;
                    open = None;
                    last_exit = Some(time);
                }
            } else if !last
                && hourly >= entry.value()
                && last_exit.map_or(true, |t| time.abs_diff(t) >= s.cooldown_ms)
            {
                let fees = -fill_fee(mark, spot)?;
                open = Some(Open {
                    time,
                    mark,
                    spot,
                    funding: 0.0,
                    fees,
                });
                equity = checked("entry equity", realized + fees)?;
            }
            ledger.equity_curve.push(EquityPoint {
                timestamp: time,
                equity,
            });
        }
        Ok(ledger)
    }
}

/// Canonical UTF-8 JSON. Serialization order follows the ledger structs.
pub fn backtest_json(input: &str) -> Result<String, Error> {
    let replay: Replay = serde_json::from_str(input).map_err(|e| invalid(e.to_string()))?;
    serde_json::to_string(&replay.run()?).map_err(|e| invalid(e.to_string()))
}
