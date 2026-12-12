use fundingkit::margin::{
    liquidation_distance, transfer, Fraction, MarginTable, Price, SignedQty, Usd,
};
use serde_json::Value;

#[test]
fn recorded_accounts() {
    let cases: Vec<Value> = serde_json::from_str(include_str!(
        "../../../fixtures/golden/margin/hyperliquid.json"
    ))
    .unwrap();
    for c in cases {
        let number = |key: &str| c[key].as_str().unwrap().parse::<f64>().unwrap();
        let table =
            MarginTable::from_columns(&[0.0], &[c["maxLeverage"].as_f64().unwrap()]).unwrap();
        let mark = Price::new(number("mark")).unwrap();
        let qty = SignedQty::new(number("qty")).unwrap();
        let equity = Usd::new(number("equity")).unwrap();
        let price = table.liquidation_price(mark, qty, equity).unwrap();
        let resolution = 1e-6 / qty.value().abs() + 1e-10;
        assert!((price.unwrap().value() - number("liquidation")).abs() <= resolution);
        let distance = liquidation_distance(mark, price).unwrap().unwrap();
        assert!((distance.value() - number("distance")).abs() <= resolution / mark.value());
        let required = table
            .required_perp_equity(
                mark,
                qty,
                Fraction::new(0.1).unwrap(),
                Usd::new(1.0).unwrap(),
            )
            .unwrap();
        let delta = transfer(required, equity, Usd::new(0.0).unwrap(), equity).unwrap();
        let maintenance = table
            .maintenance(Usd::new(mark.value() * qty.value().abs()).unwrap())
            .unwrap();
        for (actual, key) in [
            (required, "required"),
            (delta, "transfer"),
            (maintenance, "maintenance"),
        ] {
            assert!((actual.value() - number(key)).abs() <= f64::EPSILON * number(key).abs());
        }
    }
}

/// Brute-force the root of equity + q(P - mark) = maintenance(|q|P) by bisection.
fn bisect_liquidation(table: &MarginTable, mark: f64, qty: f64, equity: f64) -> f64 {
    let gap = |p: f64| {
        equity + qty * (p - mark)
            - table
                .maintenance(Usd::new(qty.abs() * p).unwrap())
                .unwrap()
                .value()
    };
    // gap is positive at the mark and falls towards liquidation.
    let (mut safe, mut gone) = if qty > 0.0 {
        (mark, 0.0)
    } else {
        (mark, mark * 1e6)
    };
    for _ in 0..200 {
        let mid = 0.5 * (safe + gone);
        if gap(mid) > 0.0 {
            safe = mid;
        } else {
            gone = mid;
        }
    }
    0.5 * (safe + gone)
}

#[test]
fn tiered_liquidation_matches_bisection_for_both_sides() {
    // Two tiers: 10x below 1,000 USD notional, 5x above.
    let table = MarginTable::from_columns(&[0.0, 1000.0], &[10.0, 5.0]).unwrap();
    let mark = Price::new(100.0).unwrap();
    for (qty, equity) in [(20.0, 400.0), (20.0, 700.0), (-20.0, 300.0), (-5.0, 100.0)] {
        let price = table
            .liquidation_price(
                mark,
                SignedQty::new(qty).unwrap(),
                Usd::new(equity).unwrap(),
            )
            .unwrap()
            .unwrap()
            .value();
        let expected = bisect_liquidation(&table, 100.0, qty, equity);
        assert!(
            (price - expected).abs() <= 1e-9 * expected,
            "qty {qty} equity {equity}: got {price}, bisection {expected}"
        );
    }
}

#[test]
fn rejects_invalid_inputs_at_each_guard() {
    let u = |v: f64| Usd::new(v).unwrap();
    let p = |v: f64| Price::new(v).unwrap();
    let q = |v: f64| SignedQty::new(v).unwrap();
    let f = |v: f64| Fraction::new(v).unwrap();
    // Each bad column on its own: fractional, below one, and both valid.
    assert!(MarginTable::from_columns(&[0.0], &[2.5]).is_err());
    assert!(MarginTable::from_columns(&[0.0], &[0.0]).is_err());
    assert!(MarginTable::from_columns(&[0.0], &[1.0]).is_ok());
    let t = MarginTable::from_columns(&[0.0, 1000.0], &[10.0, 5.0]).unwrap();
    assert!(t.maintenance(u(-1.0)).is_err());
    assert_eq!(t.maintenance(u(0.0)).unwrap().value(), 0.0);
    // liquidation_price: each guard alone.
    assert!(t.liquidation_price(p(0.0), q(1.0), u(5.0)).is_err());
    assert!(t.liquidation_price(p(10.0), q(0.0), u(5.0)).is_err());
    // A long covered beyond zero has no liquidation price (not a negative one).
    assert!(t
        .liquidation_price(p(10.0), q(1.0), u(15.0))
        .unwrap()
        .is_none());
    assert_eq!(
        t.liquidation_price(p(10.0), q(1.0), u(0.0)).unwrap(),
        Some(p(10.0))
    );
    // required_perp_equity: each guard alone, and zero shock/buffer accepted.
    assert!(t
        .required_perp_equity(p(0.0), q(-1.0), f(0.1), u(0.0))
        .is_err());
    assert!(t
        .required_perp_equity(p(10.0), q(0.0), f(0.1), u(0.0))
        .is_err());
    assert!(t
        .required_perp_equity(p(10.0), q(1.0), f(0.1), u(0.0))
        .is_err());
    assert!(t
        .required_perp_equity(p(10.0), q(-1.0), f(-0.1), u(0.0))
        .is_err());
    assert!(t
        .required_perp_equity(p(10.0), q(-1.0), f(0.1), u(-1.0))
        .is_err());
    assert!(t
        .required_perp_equity(p(10.0), q(-1.0), f(0.0), u(0.0))
        .is_ok());
    // liquidation_distance: each guard alone, zero price allowed.
    assert!(liquidation_distance(p(0.0), Some(p(1.0))).is_err());
    assert!(liquidation_distance(p(10.0), Some(p(-1.0))).is_err());
    assert_eq!(
        liquidation_distance(p(10.0), Some(p(0.0)))
            .unwrap()
            .unwrap()
            .value(),
        1.0
    );
    assert!(liquidation_distance(p(10.0), None).unwrap().is_none());
    // transfer: each negative limit alone, and exact-limit transfers accepted.
    assert!(transfer(u(-1.0), u(0.0), u(10.0), u(10.0)).is_err());
    assert!(transfer(u(1.0), u(0.0), u(-1.0), u(10.0)).is_err());
    assert!(transfer(u(1.0), u(0.0), u(10.0), u(-1.0)).is_err());
    assert_eq!(
        transfer(u(10.0), u(0.0), u(10.0), u(0.0)).unwrap().value(),
        10.0
    );
    assert_eq!(
        transfer(u(0.0), u(10.0), u(0.0), u(10.0)).unwrap().value(),
        -10.0
    );
    assert!(transfer(u(10.0), u(0.0), u(9.0), u(0.0)).is_err());
}
