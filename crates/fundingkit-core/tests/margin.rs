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
