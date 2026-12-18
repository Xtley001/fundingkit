use fundingkit::{
    stats::{regime, HourlyRate},
    Interval, Rate,
};
fn hourly(value: f64) -> HourlyRate {
    Rate::new(value, Interval::parse("1h").unwrap())
        .unwrap()
        .try_into()
        .unwrap()
}
#[test]
fn unchanged_negative_rate_is_stable() {
    assert_eq!(regime(hourly(-0.0001), hourly(-0.0001)), ("COLD", "stable"));
}

#[test]
fn recorded_statistics() {
    use fundingkit::{margin::Usd, stats};
    use serde_json::Value;
    let c: Value = serde_json::from_str(include_str!(
        "../../../fixtures/golden/stats/hyperliquid.json"
    ))
    .unwrap();
    let rows: Vec<Value> = serde_json::from_str(include_str!(
        "../../../fixtures/raw/hyperliquid/2026-12-11/funding.json"
    ))
    .unwrap();
    let num = |v: &Value| v.as_str().unwrap().parse::<f64>().unwrap();
    let history: Vec<_> = rows
        .iter()
        .take(c["count"].as_u64().unwrap() as usize)
        .map(|r| hourly(num(&r["fundingRate"])))
        .collect();
    let equity: Vec<_> = c["equity"]
        .as_array()
        .unwrap()
        .iter()
        .map(|v| Usd::new(num(v)).unwrap())
        .collect();
    let ema = stats::ema(&history, 3).unwrap().rate().value();
    assert!((ema - num(&c["ema"])).abs() <= 1e-18);
    assert_eq!(
        stats::persistence(&history, hourly(num(&c["threshold"]))),
        c["persistence"].as_u64().unwrap() as usize
    );
    assert_eq!(
        stats::regime(*history.last().unwrap(), hourly(num(&c["previous"]))),
        ("COLD", "stable")
    );
    assert!((stats::sharpe(&history).unwrap().unwrap() - num(&c["sharpe"])).abs() <= 1e-12);
    assert!((stats::drawdown(&equity).unwrap().value() - num(&c["drawdown"])).abs() <= 1e-15);
}

#[test]
fn regime_and_trend_exclude_the_band_edges() {
    for (avg, label) in [(0.0001, "COLD"), (0.0005, "NEUTRAL"), (0.0006, "HOT")] {
        assert_eq!(regime(hourly(avg), hourly(avg)), (label, "stable"));
    }
    for (delta, trend) in [
        (-0.000006, "falling"),
        (-0.000005, "stable"),
        (0.000005, "stable"),
        (0.000006, "rising"),
    ] {
        assert_eq!(regime(hourly(delta), hourly(0.0)).1, trend);
    }
}

#[test]
fn two_returns_are_enough_for_sample_sharpe() {
    let result = fundingkit::stats::sharpe(&[hourly(0.0), hourly(1.0)]).unwrap();
    assert!((result.unwrap() - 4380.0_f64.sqrt()).abs() < 1e-12);
    assert_eq!(fundingkit::stats::sharpe(&[hourly(1.0)]).unwrap(), None);
}
