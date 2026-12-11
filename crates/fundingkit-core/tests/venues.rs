use fundingkit::{
    to_interval,
    venues::{self, Terms},
    Error, Interval, Rate,
};
use proptest::prelude::*;

fn terms(interval: Interval) -> Terms {
    Terms {
        interval,
        interest: 0.0001,
        floor: -0.005,
        cap: 0.005,
    }
}

#[test]
fn recorded_hyperliquid_aggregate_premiums() {
    let rows: Vec<serde_json::Value> = serde_json::from_str(include_str!(
        "../../../fixtures/raw/hyperliquid/2026-12-11/funding.json"
    ))
    .unwrap();
    assert_eq!(rows.len(), 25);
    for r in rows {
        let decimal = |key: &str| r[key].as_str().unwrap().parse::<f64>().unwrap();
        let out = venues::hyperliquid::funding_rate(decimal("premium"), terms(Interval::HOUR), 1.0)
            .unwrap();
        assert!((out.value() - decimal("fundingRate")).abs() <= 1e-10);
        assert_eq!(out.interval(), Interval::HOUR);
    }
}

type Settle = fn(f64, Terms) -> Result<Rate, Error>;
type Predict = fn(&[f64], u64, u64, Terms) -> Result<Rate, Error>;
const RULES: [(Settle, Predict, usize); 5] = [
    (
        |p, t| venues::hyperliquid::funding_rate(p, t, 1.0),
        |s, a, b, t| venues::hyperliquid::predict_next(s, a, b, t, 1.0),
        5000,
    ),
    (
        venues::binance::funding_rate,
        venues::binance::predict_next,
        5000,
    ),
    (
        venues::bybit::funding_rate,
        venues::bybit::predict_next,
        60000,
    ),
    (venues::okx::funding_rate, venues::okx::predict_next, 60000),
    (
        venues::dydx::funding_rate,
        venues::dydx::predict_next,
        60000,
    ),
];

#[test]
fn premium_slots_and_boundaries() {
    for (i, (settle, predict, step)) in RULES.iter().enumerate() {
        for interval in [Interval::HOUR, Interval::EIGHT_HOURS] {
            let t = terms(interval);
            if (i == 0 || i == 4) && interval != Interval::HOUR {
                assert!(settle(0., t).is_err());
                continue;
            }
            let weighted = i == 2 || i == 3 || (i == 1 && interval != Interval::HOUR);
            let s = [0.002, 0.008, f64::NAN];
            let got = predict(&s, 100, 100 + *step as u64, t).unwrap();
            let avg = if weighted { 0.006 } else { 0.005 };
            assert!((got.value() - settle(avg, t).unwrap().value()).abs() < 1e-17);
            assert_eq!(
                predict(&s, 100, 99 + *step as u64, t).unwrap(),
                settle(s[0], t).unwrap()
            );
            assert!(predict(&s, 100, 99, t).is_err());
            assert!(predict(&s, 0, interval.as_ms() + 1, t).is_err());
            assert!(predict(&s, 0, interval.as_ms(), t).is_err());
            assert!(predict(&[], 0, 0, t).is_err());
            let count = interval.as_ms() as usize / step;
            let full = vec![0.015625; count];
            assert_eq!(
                predict(&full, 0, interval.as_ms(), t).unwrap(),
                settle(full[0], t).unwrap()
            );
            assert!(predict(&vec![0.; count + 1], 0, 0, t).is_err());
            assert!(settle(f64::NAN, t).is_err());
            assert!(settle(0., Terms { floor: 1., ..t }).is_err());
            assert!(settle(
                0.,
                Terms {
                    cap: f64::INFINITY,
                    ..t
                }
            )
            .is_err());
            assert_eq!(
                settle(
                    0.,
                    Terms {
                        cap: 0.,
                        floor: 0.,
                        ..t
                    }
                )
                .unwrap()
                .value(),
                0.
            );
        }
    }
    let t = terms(Interval::HOUR);
    for m in [-1.0, 10.01, f64::NAN] {
        assert!(venues::hyperliquid::funding_rate(0., t, m).is_err());
    }
    for m in [0., 2., 10.] {
        assert_eq!(
            venues::hyperliquid::funding_rate(0., t, m).unwrap().value(),
            0.0001 / 8. * m
        );
    }
}

proptest! {
    #[test]
    fn monotonic_bounded_and_scaled(p in -0.1..0.1f64, q in -0.1..0.1f64) {
        for (i,(settle,_,_)) in RULES.iter().enumerate() {
            let t = terms(Interval::HOUR);
            let a = settle(p.min(q),t).unwrap();
            let b = settle(p.max(q),t).unwrap();
            prop_assert!(a.value() <= b.value() && a.value() >= t.floor && b.value() <= t.cap);
            let base = if i==4 {p} else {p + (t.interest-p).clamp(-0.0005,0.0005)};
            let scaled=to_interval(Rate::new(base,Interval::EIGHT_HOURS).unwrap(),t.interval).unwrap().value();
            let expected=(scaled + if i==4 {t.interest} else {0.}).clamp(t.floor,t.cap);
            prop_assert!((settle(p,t).unwrap().value()-expected).abs()<1e-17);
        }
    }
}

#[test]
fn dydx_integer_sample_aggregation() {
    let t = terms(Interval::HOUR);
    for sign in [-1., 1.] {
        let samples = [sign * 0.000123, sign * 0.000128];
        assert_eq!(
            venues::dydx::predict_next(&samples, 0, 120000, t).unwrap(),
            venues::dydx::funding_rate(sign * 0.000125, t).unwrap()
        );
        assert!(venues::dydx::predict_next(&[sign * 3000.0], 0, 0, t).is_err());
    }
    for ppm in [i32::MIN, i32::MAX] {
        assert!(venues::dydx::predict_next(&[f64::from(ppm) / 1e6], 0, 0, t).is_ok());
    }
    assert!(venues::dydx::predict_next(&[0.], 0, 0, terms(Interval::EIGHT_HOURS)).is_err());
    assert!(
        venues::okx::predict_next(&[0.], 0, 0, terms(Interval::from_ms(61_000).unwrap())).is_err()
    );
}
