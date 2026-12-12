use fundingkit::backtest::backtest_json;
use serde_json::Value;
const MONTH: &str = include_str!("../../../fixtures/raw/binance/2026-11/BTCUSDT-replay.json");
const CHECKED: &str = include_str!("../../../fixtures/golden/backtest/november.json");
#[test]
fn recorded_month() {
    let bytes = backtest_json(MONTH).unwrap();
    assert_eq!(
        bytes,
        include_str!("../../../fixtures/golden/backtest/canonical.json").trim_end()
    );
    let ledger: Value = serde_json::from_str(&bytes).unwrap();
    let expected: Value = serde_json::from_str(CHECKED).unwrap();
    let positions = ledger["positions"].as_array().unwrap();
    assert_eq!(positions.len(), 1);
    let p = &positions[0];
    assert_eq!(p["reason"], "hold");
    assert_eq!(p["openedAt"], 1793491200000_i64);
    assert_eq!(p["closedAt"], 1793577600005_i64);
    let micros = |x: f64| (x * 1e6).round() as i64;
    for k in ["funding", "fees", "basis", "net"] {
        assert_eq!(
            micros(p[k].as_f64().unwrap()),
            micros(expected[k].as_str().unwrap().parse().unwrap())
        );
    }
    let curve = ledger["equityCurve"].as_array().unwrap();
    let rows: Value = serde_json::from_str(MONTH).unwrap();
    assert_eq!(curve.len(), 90);
    for (i, point) in curve.iter().enumerate() {
        assert_eq!(point["timestamp"], rows["rows"][i]["timestamp"]);
        assert_eq!(
            micros(point["equity"].as_f64().unwrap()),
            micros(
                expected["firstFourEquity"][i.min(3)]
                    .as_str()
                    .unwrap()
                    .parse()
                    .unwrap()
            )
        );
    }
    assert_eq!(backtest_json(MONTH).unwrap(), bytes);
}
