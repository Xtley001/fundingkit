#![allow(clippy::excessive_precision)] // decimal expected values written as derived
use fundingkit::carry::{
    basis_point, carry_curve, carry_json, convert_rate, funding_point, implied_rate, CurveInput,
};
use fundingkit::ErrorCode;
use fundingkit_schema::{CarrySource, Compounding, FundingRate, FuturesQuote, RateQuote};

const DAY: u64 = 86_400_000;
const C: [Compounding; 3] = [
    Compounding::Simple,
    Compounding::Compound,
    Compounding::Continuous,
];

fn close(got: f64, want: f64) {
    assert!((got - want).abs() <= 1e-15 * want.abs(), "{got} vs {want}");
}

#[test]
fn hand_worked_basis_to_implied_rate() {
    // Spot 100, future 101, 91 days to expiry: growth 1.01 over 91/365 years.
    let t = 91 * DAY;
    // Simple: 0.01 × 365/91.
    close(
        implied_rate(100.0, 101.0, t, Compounding::Simple).unwrap(),
        0.04010989010989010989,
    );
    // Annually compounded: 1.01^(365/91) − 1.
    close(
        implied_rate(100.0, 101.0, t, Compounding::Compound).unwrap(),
        0.040717800332989526308,
    );
    // Continuous: ln(1.01) × 365/91.
    close(
        implied_rate(100.0, 101.0, t, Compounding::Continuous).unwrap(),
        0.039910667707762090545,
    );
    // Backwardation gives a negative rate.
    assert!(implied_rate(101.0, 100.0, t, Compounding::Simple).unwrap() < 0.0);
    for bad in [(0.0, 1.0, t), (1.0, f64::NAN, t), (1.0, 1.0, 0)] {
        assert_eq!(
            implied_rate(bad.0, bad.1, bad.2, Compounding::Simple)
                .unwrap_err()
                .code(),
            ErrorCode::InvalidArgument
        );
    }
}

#[test]
fn conversions_round_trip_and_agree_on_growth() {
    let t = 91 * DAY;
    for from in C {
        for to in C {
            let r = convert_rate(0.05, from, to, t).unwrap();
            let back = convert_rate(r, to, from, t).unwrap();
            assert!((back - 0.05).abs() < 1e-15, "{from:?}->{to:?}: {back}");
        }
        assert_eq!(convert_rate(0.05, from, from, t).unwrap(), 0.05);
    }
    // Over exactly one year simple and compound are the same rate.
    close(
        convert_rate(0.05, Compounding::Simple, Compounding::Compound, 365 * DAY).unwrap(),
        0.05,
    );
    // A simple rate whose growth is ≤ 0 has no compound equivalent.
    assert!(convert_rate(-2.0, Compounding::Simple, Compounding::Compound, 365 * DAY).is_err());
    assert_eq!(
        convert_rate(-1.0, Compounding::Compound, Compounding::Continuous, DAY)
            .unwrap_err()
            .code(),
        ErrorCode::InvalidArgument
    );
}

fn funding(rate: f64, hours: u64) -> FundingRate {
    FundingRate {
        venue: "binance".into(),
        symbol: "BTCUSDT".into(),
        base: "BTC".into(),
        quote: "USDT".into(),
        rate,
        interval_ms: hours * 3_600_000,
        timestamp: 1_797_171_813_000,
        next_funding_time: None,
        predicted: Some(true),
        premium: None,
        interest_rate: None,
        cap: None,
        floor: None,
        mark_price: None,
        index_price: None,
        open_interest_usd: None,
    }
}

#[test]
fn funding_is_normalized_through_the_core() {
    let simple = funding_point(&funding(0.0001, 8), Compounding::Simple).unwrap();
    assert_eq!(simple.source, CarrySource::Funding);
    assert_eq!(simple.tenor_ms, 8 * 3_600_000);
    // Same number the core's annualize gives: 0.0001 × 1095.
    let core = fundingkit::annualize(
        fundingkit::Rate::new(0.0001, fundingkit::Interval::parse("8h").unwrap()).unwrap(),
        fundingkit::Method::Simple,
    )
    .unwrap();
    assert_eq!(simple.rate, core);
    close(
        funding_point(&funding(0.0001, 8), Compounding::Compound)
            .unwrap()
            .rate,
        0.115713962791686635654,
    );
    close(
        funding_point(&funding(0.0001, 8), Compounding::Continuous)
            .unwrap()
            .rate,
        0.109494525364972627190,
    );
}

fn quote(expiry_days: u64, price: f64) -> FuturesQuote {
    FuturesQuote {
        venue: "okx".into(),
        symbol: format!("BTC-USD-{expiry_days}"),
        base: "BTC".into(),
        quote: "USD".into(),
        expiry: 1_000 + (expiry_days * DAY) as i64,
        price,
        index_price: 100.0,
        timestamp: 1_000,
        inverse: true,
    }
}

#[test]
fn futures_tenor_handles_full_timestamp_range() {
    let mut q = quote(1, 100.0);
    q.timestamp = i64::MIN;
    q.expiry = i64::MAX;
    assert_eq!(
        basis_point(&q, Compounding::Simple).unwrap().tenor_ms,
        u64::MAX
    );
    std::mem::swap(&mut q.timestamp, &mut q.expiry);
    assert_eq!(
        basis_point(&q, Compounding::Simple).unwrap_err().code(),
        ErrorCode::InvalidArgument
    );
}

#[test]
fn curve_is_sorted_by_tenor_and_carries_its_basis() {
    let input = CurveInput {
        funding: vec![funding(0.0001, 8)],
        futures: vec![quote(182, 102.0), quote(91, 101.0)],
        rates: vec![RateQuote {
            source: CarrySource::Lending,
            venue: "aave".into(),
            asset: "USDC".into(),
            rate: 0.05,
            compounding: Compounding::Compound,
            tenor_ms: DAY,
            timestamp: 5,
        }],
        compounding: Compounding::Simple,
    };
    let curve = carry_curve(&input).unwrap();
    let tenors: Vec<u64> = curve.iter().map(|p| p.tenor_ms).collect();
    assert_eq!(tenors, vec![8 * 3_600_000, DAY, 91 * DAY, 182 * DAY]);
    assert!(curve.iter().all(|p| p.compounding == Compounding::Simple));
    let basis = &curve[2];
    assert_eq!(basis.source, CarrySource::Basis);
    assert_eq!(basis.expiry, Some(1_000 + (91 * DAY) as i64));
    close(basis.rate, 0.04010989010989010989);
    assert_eq!(
        basis,
        &basis_point(&quote(91, 101.0), Compounding::Simple).unwrap()
    );
    // An expired future is an error, not a silently dropped point.
    let mut expired = input.clone();
    expired.futures[0].expiry = 1_000;
    let error = carry_curve(&expired).unwrap_err();
    assert_eq!(error.code(), ErrorCode::InvalidArgument);
    assert_eq!(error.detail(), "BTC-USD-182 expired at 1000");
    assert_eq!(
        error.to_string(),
        format!("invalid_argument: {}", error.detail())
    );
}

#[test]
fn equal_tenors_sort_by_source_before_venue_and_symbol() {
    let rates = [
        CarrySource::Staking,
        CarrySource::Borrow,
        CarrySource::Lending,
    ]
    .into_iter()
    .map(|source| RateQuote {
        source,
        venue: "aave".into(),
        asset: "BTC".into(),
        rate: 0.01,
        compounding: Compounding::Simple,
        tenor_ms: DAY,
        timestamp: 0,
    })
    .collect();
    let input = CurveInput {
        funding: vec![funding(0.0, 24)],
        futures: vec![quote(1, 100.0)],
        rates,
        compounding: Compounding::Simple,
    };
    let sources: Vec<_> = carry_curve(&input)
        .unwrap()
        .into_iter()
        .map(|p| p.source)
        .collect();
    assert_eq!(
        sources,
        [
            CarrySource::Funding,
            CarrySource::Basis,
            CarrySource::Lending,
            CarrySource::Borrow,
            CarrySource::Staking
        ]
    );
}

#[test]
fn json_entry_point() {
    let out = carry_json(
        "implied_rate",
        r#"{"spot":100,"future":101,"tenorMs":7862400000,"compounding":"simple"}"#,
    )
    .unwrap();
    let v: serde_json::Value = serde_json::from_str(&out).unwrap();
    close(v["rate"].as_f64().unwrap(), 0.04010989010989010989);
    let out = carry_json(
        "convert_rate",
        r#"{"rate":0.05,"from":"simple","to":"simple","tenorMs":1}"#,
    )
    .unwrap();
    assert_eq!(out, r#"{"rate":0.05}"#);
    assert_eq!(
        carry_json("nope", "{}").unwrap_err().code(),
        ErrorCode::InvalidArgument
    );
}
