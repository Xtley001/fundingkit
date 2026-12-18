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

fn replay() -> fundingkit::backtest::Replay {
    serde_json::from_str(MONTH).unwrap()
}

#[test]
fn rejects_invalid_strategy_and_trade_prices() {
    for bad in [0.0, -1.0, f64::INFINITY, f64::NAN] {
        let mut run = replay();
        run.strategy.quantity = bad;
        assert!(run.run().is_err());
        let mut run = replay();
        run.strategy.initial_equity = bad;
        assert!(run.run().is_err());
        let mut run = replay();
        run.prices[0].perp_mark = Some(bad);
        assert!(run.run().is_err());
        let mut run = replay();
        run.prices[0].spot_price = bad;
        assert!(run.run().is_err());
    }
    let mut run = replay();
    run.strategy.max_hold_ms = 0;
    let err = run.run().expect_err("zero holding period");
    assert_eq!(
        err.detail(),
        "invalid thresholds, duration, equity or quantity"
    );
    assert_eq!(
        err.to_string(),
        format!("invalid_argument: {}", err.detail())
    );
}

#[test]
fn ignores_unrelated_rows_and_predictions_before_duplicate_check() {
    let mut run = replay();
    let expected = run.run().unwrap().equity_curve.len();
    for field in ["venue", "symbol", "predicted"] {
        let mut other = run.rows[0].clone();
        match field {
            "venue" => other.venue = "other".into(),
            "symbol" => other.symbol = "other".into(),
            _ => other.predicted = Some(true),
        }
        run.rows.push(other);
    }
    assert_eq!(run.run().unwrap().equity_curve.len(), expected);
    run.rows.push(run.rows[0].clone());
    assert!(run.run().is_err());
    let mut run = replay();
    run.rows[0].timestamp = -1;
    let err = run.run().expect_err("negative settlement timestamp");
    assert_eq!(err.detail(), "duplicate or invalid settlement timestamp");
}

#[test]
fn equal_thresholds_allow_entry_and_maker_fees_apply_to_both_legs() {
    let mut run = replay();
    run.strategy.entry_per_hour = 0.0;
    run.strategy.exit_per_hour = 0.0;
    run.strategy.maker_fraction = 1.0;
    let ledger = run.run().unwrap();
    let trade = &ledger.positions[0];
    let fees = (trade.entry_mark + trade.exit_mark) * 0.0002
        + (trade.entry_spot + trade.exit_spot) * 0.001;
    assert!((trade.fees + fees).abs() < 1e-9);
    run.strategy.exit_per_hour = 0.01;
    assert!(run.run().is_err());
}

#[test]
fn a_single_settlement_cannot_open_a_position() {
    let mut run = replay();
    run.rows.truncate(1);
    run.strategy.entry_per_hour = 0.0;
    let ledger = run.run().unwrap();
    assert_eq!(ledger.equity_curve[0].equity, run.strategy.initial_equity);
}
