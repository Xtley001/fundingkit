//! Property tests for `to_interval` (proptest).

use fundingkit::{to_interval, ErrorCode, Interval, Rate};
use proptest::prelude::*;

fn interval() -> impl Strategy<Value = Interval> {
    prop_oneof![
        // venue-realistic: 1m .. 30d
        (1u64..=43_200).prop_map(|m| Interval::from_ms(m * 60_000).unwrap()),
        // anything valid
        (1u64..=Interval::MAX_MS).prop_map(|ms| Interval::from_ms(ms).unwrap()),
    ]
}

fn rate_value() -> impl Strategy<Value = f64> {
    prop_oneof![-0.05f64..0.05, -1e6f64..1e6, proptest::num::f64::NORMAL]
}

fn ulps(a: f64, b: f64) -> u64 {
    if a == b {
        return 0;
    }
    let (ia, ib) = (a.to_bits() as i64, b.to_bits() as i64);
    let key = |i: i64| if i < 0 { i64::MIN - i } else { i };
    key(ia).abs_diff(key(ib))
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(20_000))]

    #[test]
    fn same_interval_is_exact_identity(v in rate_value(), i in interval()) {
        let r = Rate::new(v, i).unwrap();
        prop_assert_eq!(to_interval(r, i).unwrap(), r);
    }

    #[test]
    fn result_carries_target_interval(v in -1.0f64..1.0, a in interval(), b in interval()) {
        let out = to_interval(Rate::new(v, a).unwrap(), b);
        if let Ok(out) = out {
            prop_assert_eq!(out.interval(), b);
        }
    }

    #[test]
    fn round_trip_is_within_4_ulp(v in -0.05f64..0.05, a in interval(), b in interval()) {
        let r = Rate::new(v, a).unwrap();
        if let Ok(there) = to_interval(r, b) {
            if there.value() != 0.0 && there.value().is_normal() {
                let back = to_interval(there, a).unwrap();
                prop_assert!(ulps(back.value(), v) <= 4, "{} -> {} -> {}", v, there.value(), back.value());
            }
        }
    }

    #[test]
    fn sign_is_preserved(v in rate_value(), a in interval(), b in interval()) {
        if let Ok(out) = to_interval(Rate::new(v, a).unwrap(), b) {
            prop_assert!(out.value() == 0.0 || out.value().signum() == v.signum());
        }
    }

    #[test]
    fn longer_target_never_shrinks_magnitude(v in rate_value(), a in interval(), k in 2u64..1000) {
        if let Ok(b) = Interval::from_ms(a.as_ms().saturating_mul(k)) {
            if let Ok(out) = to_interval(Rate::new(v, a).unwrap(), b) {
                prop_assert!(out.value().abs() >= v.abs());
            }
        }
    }

    #[test]
    fn whole_multiples_are_exact(v in -1e6f64..1e6, a in interval(), k in 1u64..10_000) {
        if let Ok(b) = Interval::from_ms(a.as_ms().saturating_mul(k)) {
            #[allow(clippy::cast_precision_loss)]
            let expected = v * k as f64;
            prop_assert_eq!(to_interval(Rate::new(v, a).unwrap(), b).unwrap().value(), expected);
            prop_assert_eq!(to_interval(Rate::new(expected, b).unwrap(), a).unwrap().value(), expected / k as f64);
        }
    }

    #[test]
    fn only_errors_on_overflow(v in proptest::num::f64::NORMAL, a in interval(), b in interval()) {
        match to_interval(Rate::new(v, a).unwrap(), b) {
            Ok(out) => prop_assert!(out.value().is_finite()),
            Err(e) => {
                prop_assert_eq!(e.code(), ErrorCode::Overflow);
                prop_assert!(b > a);
            }
        }
    }

    #[test]
    fn parse_display_round_trip(i in interval()) {
        prop_assert_eq!(Interval::parse(&i.to_string()).unwrap(), i);
    }

    #[test]
    fn parse_never_panics(s in r"\PC{0,24}") {
        let _ = Interval::parse(&s);
    }
}
