//! Rust parity adapter: `fundingkit-parity <cases.json>` → results JSON on stdout.
//!
//! Input: `{"cases": [{"id", "fn", "args"}]}`. Output: `{"<id>": <dispatch output>}`.

mod dispatch;

use serde_json::{Map, Value};
use std::process::ExitCode;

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
        let f = case["fn"].as_str().expect("fn");
        out.insert(id, dispatch::run(f, &case["args"]));
    }
    println!("{}", Value::Object(out));
    ExitCode::SUCCESS
}
