//! Runs venue parity cases through the Rust core (used by tools/parity/venues.py).
use fundingkit::{
    venues::{self, Terms},
    Error, Interval, Rate,
};
use serde_json::Value;

fn numeric(v: &Value) -> f64 {
    v.as_str().unwrap().parse().unwrap()
}

fn run(c: &Value) -> Result<Rate, Error> {
    let terms = Terms {
        interval: Interval::from_ms(c["interval"].as_u64().unwrap())?,
        interest: numeric(&c["interest"]),
        floor: numeric(&c["floor"]),
        cap: numeric(&c["cap"]),
    };
    let start = 0;
    let now = c["now"].as_u64().unwrap();
    let samples: Vec<f64> = c["samples"]
        .as_array()
        .unwrap()
        .iter()
        .map(numeric)
        .collect();
    let predict = c["predict"].as_bool().unwrap();
    let mult = numeric(&c["multiplier"]);
    let damper = c.get("damper").map_or(0.0005, numeric);
    match (c["venue"].as_str().unwrap(), predict) {
        ("hyperliquid", true) => {
            venues::hyperliquid::predict_next(&samples, start, now, terms, mult, damper)
        }
        ("hyperliquid", false) => {
            venues::hyperliquid::funding_rate(samples[0], terms, mult, damper)
        }
        ("binance", true) => venues::binance::predict_next(&samples, start, now, terms),
        ("binance", false) => venues::binance::funding_rate(samples[0], terms),
        ("bybit", true) => venues::bybit::predict_next(&samples, start, now, terms),
        ("bybit", false) => venues::bybit::funding_rate(samples[0], terms),
        ("okx", true) => venues::okx::predict_next(&samples, start, now, terms),
        ("okx", false) => venues::okx::funding_rate(samples[0], terms),
        ("dydx", true) => venues::dydx::predict_next(&samples, start, now, terms),
        ("dydx", false) => venues::dydx::funding_rate(samples[0], terms),
        _ => unreachable!(),
    }
}

pub fn batch(input: &str) -> String {
    let cases: Vec<Value> = serde_json::from_str(input).unwrap();
    let results: Vec<_> = cases
        .iter()
        .map(|c| match run(c) {
            Ok(r) => format!("{:016x}/{}", r.value().to_bits(), r.interval().as_ms()),
            Err(e) => e.code().as_str().to_owned(),
        })
        .collect();
    serde_json::to_string(&results).unwrap()
}
