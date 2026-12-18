//! Every shared golden fixture (`fixtures/golden/*.json`) through the Rust core.
//! The same files run in Python, Node and WASM via `tools/parity/run.py`.

#[allow(dead_code)]
#[path = "../../../tools/parity/src/dispatch.rs"]
mod dispatch;

use serde_json::Value;
use std::path::Path;

/// Legacy `to_interval.json` cases put their arguments at the top level.
fn args(case: &Value) -> Value {
    if case.get("args").is_some() {
        case["args"].clone()
    } else {
        serde_json::json!({ "rate": case["rate"], "target": case["target"] })
    }
}

fn close(got: f64, want: f64, rel: f64) -> bool {
    got == want || (got - want).abs() <= want.abs() * rel
}

#[test]
fn golden_fixtures() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../fixtures/golden");
    let mut checked = 0;
    let mut failures = Vec::new();
    for entry in std::fs::read_dir(&dir).unwrap() {
        let path = entry.unwrap().path();
        // Venue goldens live in `venues/` and have their own replay test.
        if path.extension().is_none_or(|e| e != "json") {
            continue;
        }
        let doc: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        let function = doc["function"].as_str().unwrap();
        let rel = doc["tolerance"]["relative"].as_f64().unwrap();
        for case in doc["cases"].as_array().unwrap() {
            let id = case["id"].as_str().unwrap();
            let got = dispatch::run(function, &args(case));
            let expect = case["expect"].as_object().unwrap();
            checked += 1;
            if let Some(code) = expect.get("error") {
                if got.get("error") != Some(code) {
                    failures.push(format!("{function}/{id}: want error {code}, got {got}"));
                }
                continue;
            }
            for (field, want) in expect {
                let g = &got[field];
                let ok = match want {
                    Value::Null => g.is_null(),
                    Value::Number(n) => g.as_u64() == n.as_u64() && g.as_u64().is_some(),
                    Value::String(w) if w.starts_with("str:") => g.as_str() == Some(w.as_str()),
                    Value::String(w) => g
                        .as_str()
                        .is_some_and(|g| close(g.parse().unwrap(), w.parse().unwrap(), rel)),
                    _ => false,
                };
                if !ok {
                    failures.push(format!("{function}/{id}.{field}: want {want}, got {got}"));
                }
            }
        }
    }
    assert!(
        failures.is_empty(),
        "{} failures:\n{}",
        failures.len(),
        failures.join("\n")
    );
    assert!(checked >= 100, "only {checked} golden cases found");
}
