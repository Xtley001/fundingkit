//! A plain description of the schema, used for code generation.

/// Field type in the language-neutral model.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Ty {
    Str,
    /// IEEE-754 double.
    Float,
    /// Integer; JSON number, exact up to 2^53.
    Int,
    Bool,
    /// Another type in the model, by name.
    Named(&'static str),
    /// List of another type in the model, by name.
    ListOf(&'static str),
}

#[derive(Debug, Clone, Copy)]
pub struct Field {
    /// snake_case name; JSON uses the camelCase form.
    pub name: &'static str,
    pub ty: Ty,
    pub optional: bool,
    pub doc: &'static str,
}

#[derive(Debug, Clone, Copy)]
pub enum TypeDef {
    Struct {
        name: &'static str,
        doc: &'static str,
        fields: &'static [Field],
    },
    Enum {
        name: &'static str,
        doc: &'static str,
        variants: &'static [&'static str],
    },
}

impl TypeDef {
    pub const fn name(&self) -> &'static str {
        match self {
            TypeDef::Struct { name, .. } | TypeDef::Enum { name, .. } => name,
        }
    }
}

const fn req(name: &'static str, ty: Ty, doc: &'static str) -> Field {
    Field {
        name,
        ty,
        optional: false,
        doc,
    }
}
const fn opt(name: &'static str, ty: Ty, doc: &'static str) -> Field {
    Field {
        name,
        ty,
        optional: true,
        doc,
    }
}

use Ty::*;

/// The whole schema, in dependency order.
pub const MODEL: &[TypeDef] = &[
    TypeDef::Struct {
        name: "FundingRate",
        doc: "A funding rate observed on (or predicted for) a venue.",
        fields: &[
            req("venue", Str, "Venue id, e.g. \"hyperliquid\", \"binance\"."),
            req("symbol", Str, "Venue-native symbol."),
            req("base", Str, "Normalized base asset, e.g. \"BTC\"."),
            req("quote", Str, "Normalized quote asset, e.g. \"USD\"."),
            req("rate", Float, "Decimal rate per interval (0.0001 = 0.01%)."),
            req(
                "interval_ms",
                Int,
                "Interval the rate applies to, in ms (3600000 = 1h).",
            ),
            req(
                "timestamp",
                Int,
                "UTC ms the rate applies to or was observed.",
            ),
            opt(
                "next_funding_time",
                Int,
                "UTC ms of the next funding settlement.",
            ),
            opt(
                "predicted",
                Bool,
                "True if this is an estimate for the current interval.",
            ),
            opt("premium", Float, "Premium component, decimal per interval."),
            opt(
                "interest_rate",
                Float,
                "Interest component, decimal per interval.",
            ),
            opt(
                "cap",
                Float,
                "Upper clamp on the rate, decimal per interval.",
            ),
            opt(
                "floor",
                Float,
                "Lower clamp on the rate, decimal per interval.",
            ),
            opt("mark_price", Float, "Mark price at `timestamp`."),
            opt("index_price", Float, "Index (oracle) price at `timestamp`."),
            opt("open_interest_usd", Float, "Open interest in USD."),
        ],
    },
    TypeDef::Struct {
        name: "FundingPayment",
        doc: "A funding cash flow on a position. Positive amount = received.",
        fields: &[
            req("venue", Str, "Venue id."),
            req("symbol", Str, "Venue-native symbol."),
            req("timestamp", Int, "UTC ms of the settlement."),
            req(
                "amount",
                Float,
                "Cash flow in quote currency; positive = received.",
            ),
            req(
                "rate",
                Float,
                "Rate applied, decimal per the venue's interval.",
            ),
            req(
                "position_size",
                Float,
                "Signed position size in base units (negative = short).",
            ),
        ],
    },
    TypeDef::Enum {
        name: "FeeSource",
        doc: "Where a fee schedule came from.",
        variants: &["live", "tier", "fallback"],
    },
    TypeDef::Struct {
        name: "Fees",
        doc: "Fee rates as decimal fractions of notional (0.00045 = 4.5 bps).",
        fields: &[
            req("maker_perp", Float, "Perp maker fee."),
            req("taker_perp", Float, "Perp taker fee."),
            opt("maker_spot", Float, "Spot maker fee."),
            opt("taker_spot", Float, "Spot taker fee."),
            req(
                "source",
                Named("FeeSource"),
                "Where these numbers came from.",
            ),
        ],
    },
    TypeDef::Enum {
        name: "LegKind",
        doc: "Instrument type of a leg.",
        variants: &["perp", "spot", "future"],
    },
    TypeDef::Enum {
        name: "Side",
        doc: "Direction of a leg.",
        variants: &["long", "short"],
    },
    TypeDef::Struct {
        name: "Leg",
        doc: "One leg of a carry position.",
        fields: &[
            req("venue", Str, "Venue id."),
            req("symbol", Str, "Venue-native symbol."),
            req("kind", Named("LegKind"), "Instrument type."),
            req("side", Named("Side"), "Direction."),
            req(
                "qty",
                Float,
                "Size in base units (always positive; direction is `side`).",
            ),
            req(
                "entry_price",
                Float,
                "Average entry price in quote currency.",
            ),
        ],
    },
    TypeDef::Struct {
        name: "CarryPosition",
        doc: "A multi-leg carry position (e.g. short perp + long spot).",
        fields: &[
            req("legs", ListOf("Leg"), "The legs, in entry order."),
            req("opened_at", Int, "UTC ms the position was opened."),
        ],
    },
];

/// snake_case → camelCase, as serde's `rename_all = "camelCase"` does it.
pub fn camel(snake: &str) -> String {
    let mut out = String::with_capacity(snake.len());
    let mut upper = false;
    for c in snake.chars() {
        if c == '_' {
            upper = true;
        } else if upper {
            out.extend(c.to_uppercase());
            upper = false;
        } else {
            out.push(c);
        }
    }
    out
}
