//! Rust parity adapter: `fundingkit-parity <cases.json>` → results JSON on stdout.
//!
//! Every adapter (Rust, Python, Node, WASM) prints the same shape:
//! `{"<id>": {"value": "<shortest round-trip repr>", "intervalMs": n} | {"error": "<code>"}}`.

use fundingkit::{to_interval, Error, Interval, Rate};
use serde_json::{json, Map, Value};
use std::process::ExitCode;

fn number(v: &Value) -> f64 {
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

fn interval(v: &Value) -> Result<Interval, Error> {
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

fn run(case: &Value) -> Result<Rate, Error> {
    let rate = Rate::new(
        number(&case["rate"]["value"]),
        interval(&case["rate"]["interval"])?,
    )?;
    to_interval(rate, interval(&case["target"])?)
}

fn main() -> ExitCode {
    let Some(path) = std::env::args().nth(1) else {
        eprintln!("usage: fundingkit-parity <cases.json>");
        return ExitCode::FAILURE;
    };
    let doc: Value = serde_json::from_str(&std::fs::read_to_string(path).expect("read cases"))
        .expect("parse cases");
    let mut out = Map::new();
    for case in doc["cases"].as_array().expect("cases array") {
        let id = case["id"].as_str().expect("id").to_string();
        let result = match run(case) {
            // `{:?}` on f64 is the shortest repr that round-trips.
            Ok(r) => {
                json!({ "value": format!("{:?}", r.value()), "intervalMs": r.interval().as_ms() })
            }
            Err(e) => json!({ "error": e.code().as_str() }),
        };
        out.insert(id, result);
    }
    println!("{}", Value::Object(out));
    ExitCode::SUCCESS
}
