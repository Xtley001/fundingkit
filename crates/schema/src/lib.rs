//! Shared fundingkit data types (schema v0).
//!
//! The Rust structs below are the source of truth. [`MODEL`] describes them
//! field by field; `cargo run -p fundingkit-schema --bin codegen` turns the
//! model into TypeScript (`bindings/node/schema.d.ts`) and Python
//! (`bindings/python/python/fundingkit/schema.py`). A test checks that the
//! model and the serde output of every struct agree, so they cannot drift.
//!
//! JSON field names are camelCase. Timestamps are UTC milliseconds. Rates are
//! decimal fractions per `intervalMs` (`0.0001` = 0.01%).

#![forbid(unsafe_code)]

pub mod model;
pub use model::MODEL;

use serde::{Deserialize, Serialize};

/// Version of the shared schema. Bumped on any breaking change.
pub const SCHEMA_VERSION: &str = "0";

/// A funding rate observed on (or predicted for) a venue.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct FundingRate {
    pub venue: String,
    pub symbol: String,
    pub base: String,
    pub quote: String,
    pub rate: f64,
    pub interval_ms: u64,
    pub timestamp: i64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub next_funding_time: Option<i64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub predicted: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub premium: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub interest_rate: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub cap: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub floor: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub mark_price: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub index_price: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub open_interest_usd: Option<f64>,
}

/// A funding cash flow on a position. Positive `amount` = received.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct FundingPayment {
    pub venue: String,
    pub symbol: String,
    pub timestamp: i64,
    pub amount: f64,
    pub rate: f64,
    pub position_size: f64,
}

/// Where a fee schedule came from.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum FeeSource {
    Live,
    Tier,
    Fallback,
}

/// Fee rates as decimal fractions of notional (`0.00045` = 4.5 bps).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Fees {
    pub maker_perp: f64,
    pub taker_perp: f64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub maker_spot: Option<f64>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub taker_spot: Option<f64>,
    pub source: FeeSource,
}

/// Instrument type of a leg.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum LegKind {
    Perp,
    Spot,
    Future,
}

/// Direction of a leg.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Side {
    Long,
    Short,
}

/// One leg of a carry position.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Leg {
    pub venue: String,
    pub symbol: String,
    pub kind: LegKind,
    pub side: Side,
    pub qty: f64,
    pub entry_price: f64,
}

/// A multi-leg carry position (e.g. short perp + long spot).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct CarryPosition {
    pub legs: Vec<Leg>,
    pub opened_at: i64,
}
