//! Runs one shared case (`{"fn", "args"}`) through the Rust core.
//!
//! Shared by the parity binary and `crates/fundingkit-core/tests/golden.rs`
//! (included there with `#[path]`), so the fixtures are checked by plain
//! `cargo test` and by mutation testing.
//!
//! Output: `{"<field>": "<shortest round-trip repr>" | null, ...}` or
//! `{"error": "<code>"}`. Every adapter, in every language, prints this shape.

use fundingkit::{
    annualize, annualize_history, breakeven_hours, deannualize, net_carry, normalize,
    round_trip_cost, spread, to_interval, walk_book, BookLevel, Bps, Error, ErrorCode, Fees,
    Interval, Method, Rate, RateUnit, Side,
};
use serde_json::{json, Value};

/// A number from JSON, or one of the strings `"NaN"`, `"Infinity"`, `"-Infinity"`.
pub fn number(v: &Value) -> f64 {
    match v {
        Value::String(s) => match s.as_str() {
            "NaN" => f64::NAN,
            "Infinity" => f64::INFINITY,
            "-Infinity" => f64::NEG_INFINITY,
            other => other.parse().expect("numeric string"),
        },
        other => other.as_f64().expect("number"),
    }
}

pub fn interval(v: &Value) -> Result<Interval, Error> {
    match v {
        Value::String(s) => Interval::parse(s),
        Value::Number(n) => match (n.as_u64(), n.as_i64()) {
            (Some(ms), _) => Interval::from_ms(ms),
            (None, Some(_)) => Interval::from_ms(0), // negative integer
            _ => Interval::from_ms_f64(n.as_f64().unwrap_or(f64::NAN)),
        },
        _ => Interval::from_ms(0),
    }
}

fn rate(v: &Value) -> Result<Rate, Error> {
    Rate::new(number(&v["value"]), interval(&v["interval"])?)
}

fn text(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

fn repr(x: f64) -> Value {
    // `{:?}` on f64 is the shortest repr that round-trips.
    Value::String(format!("{x:?}"))
}

fn rate_out(r: Rate) -> Value {
    json!({ "value": repr(r.value()), "intervalMs": r.interval().as_ms() })
}

/// Nested JSON → `{"a.b.0.c": "<repr>" | null}`, numbers as shortest round-trip repr.
fn flatten(v: &Value) -> Value {
    fn walk(prefix: &str, v: &Value, out: &mut serde_json::Map<String, Value>) {
        let key = |k: &str| {
            if prefix.is_empty() {
                k.to_string()
            } else {
                format!("{prefix}.{k}")
            }
        };
        match v {
            Value::Object(m) => m.iter().for_each(|(k, x)| walk(&key(k), x, out)),
            Value::Array(a) => a
                .iter()
                .enumerate()
                .for_each(|(i, x)| walk(&key(&i.to_string()), x, out)),
            Value::Null => {
                out.insert(prefix.to_string(), Value::Null);
            }
            Value::String(s) => {
                out.insert(prefix.to_string(), Value::String(format!("str:{s}")));
            }
            other => {
                out.insert(prefix.to_string(), repr(other.as_f64().expect("number")));
            }
        }
    }
    let mut out = serde_json::Map::new();
    walk("", v, &mut out);
    Value::Object(out)
}

fn run_inner(f: &str, a: &Value) -> Result<Value, Error> {
    Ok(match f {
        "to_interval" => rate_out(to_interval(rate(&a["rate"])?, interval(&a["target"])?)?),
        "normalize" => rate_out(normalize(
            number(&a["value"]),
            RateUnit::parse(text(&a["unit"]))?,
            interval(&a["interval"])?,
        )?),
        "annualize" => {
            json!({ "value": repr(annualize(rate(&a["rate"])?, Method::parse(text(&a["method"]))?)?) })
        }
        "deannualize" => rate_out(deannualize(
            number(&a["annual"]),
            Method::parse(text(&a["method"]))?,
            interval(&a["interval"])?,
        )?),
        "annualize_history" => {
            let rates = a["rates"]
                .as_array()
                .expect("rates")
                .iter()
                .map(rate)
                .collect::<Result<Vec<_>, _>>()?;
            json!({ "value": repr(annualize_history(&rates, Method::parse(text(&a["method"]))?)?) })
        }
        "round_trip_cost" => {
            let legs = a["legs"]
                .as_array()
                .expect("legs")
                .iter()
                .map(|l| {
                    Ok(Fees::new(
                        Bps::new(number(&l["maker"]))?,
                        Bps::new(number(&l["taker"]))?,
                    ))
                })
                .collect::<Result<Vec<_>, Error>>()?;
            json!({ "value": repr(round_trip_cost(&legs, number(&a["makerFraction"]))?) })
        }
        "walk_book" => {
            let levels: Vec<BookLevel> = a["levels"]
                .as_array()
                .expect("levels")
                .iter()
                .map(|l| BookLevel {
                    price: number(&l[0]),
                    size: number(&l[1]),
                })
                .collect();
            let fill = walk_book(&levels, Side::parse(text(&a["side"]))?, number(&a["qty"]))?;
            json!({
                "avgPrice": repr(fill.avg_price),
                "worstPrice": repr(fill.worst_price),
                "slippage": repr(fill.slippage),
            })
        }
        "breakeven_hours" => {
            let h = breakeven_hours(rate(&a["rate"])?, number(&a["cost"]))?;
            json!({ "value": h.map_or(Value::Null, repr) })
        }
        "net_carry" => {
            let c = net_carry(
                rate(&a["rate"])?,
                interval(&a["hold"])?,
                number(&a["cost"]),
                number(&a["notional"]),
            )?;
            json!({ "gross": repr(c.gross), "fees": repr(c.fees), "net": repr(c.net), "apr": repr(c.apr) })
        }
        "spread" => rate_out(spread(rate(&a["short"])?, rate(&a["long"])?)?),
        f if f.starts_with("carry_") => {
            let out = fundingkit::carry::carry_json(&f[6..], &a.to_string())?;
            flatten(&serde_json::from_str(&out).expect("core emits JSON"))
        }
        f if f.starts_with("pnl_") => {
            let out = fundingkit::pnl::pnl_json(&f[4..], &a.to_string())?;
            flatten(&serde_json::from_str(&out).expect("core emits JSON"))
        }
        other => {
            return Err(Error::new(
                ErrorCode::InvalidArgument,
                format!("unknown function {other}"),
            ))
        }
    })
}

/// Run `function` on `args` and return the adapter output shape.
pub fn run(function: &str, args: &Value) -> Value {
    match run_inner(function, args) {
        Ok(v) => v,
        Err(e) => json!({ "error": e.code().as_str() }),
    }
}
