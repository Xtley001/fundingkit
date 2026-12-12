//! Property tests for L4: margin, stats (proptest).

use fundingkit::margin::{liquidation_distance, MarginTable, Price, SignedQty, Usd};
use fundingkit::stats::{self, HourlyRate};
use fundingkit::{Interval, Rate};
use proptest::prelude::*;

/// One to four tiers: floors strictly increasing from zero, leverage non-increasing.
fn table() -> impl Strategy<Value = (Vec<f64>, Vec<f64>)> {
    prop::collection::vec((1.0f64..1e6, 0u32..3), 0..4).prop_flat_map(|steps| {
        (50u32..=60).prop_map(move |top| {
            let mut floors = vec![0.0];
            let mut leverage = vec![f64::from(top)];
            for &(gap, drop) in &steps {
                floors.push(floors.last().unwrap() + gap);
                let next = (leverage.last().unwrap() - f64::from(drop) * 15.0).max(1.0);
                leverage.push(next);
            }
            (floors, leverage)
        })
    })
}

fn hourly(v: f64) -> HourlyRate {
    Rate::new(v, Interval::HOUR).unwrap().try_into().unwrap()
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(5000))]

    /// Maintenance is continuous at every tier boundary and non-decreasing in notional.
    #[test]
    fn maintenance_continuous_and_monotone((floors, lev) in table(), a in 0.0f64..5e6, b in 0.0f64..5e6) {
        let t = MarginTable::from_columns(&floors, &lev).unwrap();
        let m = |x: f64| t.maintenance(Usd::new(x).unwrap()).unwrap().value();
        let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
        prop_assert!(m(lo) <= m(hi) + 1e-9 * m(hi).abs());
        for &f in &floors[1..] {
            let below = m(f * (1.0 - 1e-12));
            let at = m(f);
            prop_assert!((at - below).abs() <= 1e-6 * at.max(1.0));
        }
    }

    /// The returned price is the root: equity at the new mark equals maintenance there,
    /// and it lies on the adverse side of the mark.
    #[test]
    fn liquidation_price_is_the_root(
        (floors, lev) in table(),
        mark in 0.01f64..1e5,
        size in 1e-3f64..1e3,
        short in any::<bool>(),
        cushion in 0.0f64..3.0,
    ) {
        let t = MarginTable::from_columns(&floors, &lev).unwrap();
        let qty = if short { -size } else { size };
        let maint = t.maintenance(Usd::new(mark * size).unwrap()).unwrap().value();
        let equity = maint * (1.0 + cushion) + 1e-9;
        let price = t
            .liquidation_price(Price::new(mark).unwrap(), SignedQty::new(qty).unwrap(), Usd::new(equity).unwrap())
            .unwrap();
        match price {
            None => prop_assert!(!short),
            Some(p) => {
                let p = p.value();
                if short { prop_assert!(p >= mark * (1.0 - 1e-12)); } else { prop_assert!(p <= mark * (1.0 + 1e-12)); }
                let at_p = equity + qty * (p - mark);
                let need = t.maintenance(Usd::new(size * p).unwrap()).unwrap().value();
                let scale = equity.abs().max(size * mark).max(1.0);
                prop_assert!((at_p - need).abs() <= 1e-9 * scale, "gap {} at {}", at_p - need, p);
                let d = liquidation_distance(Price::new(mark).unwrap(), Some(Price::new(p).unwrap())).unwrap().unwrap();
                prop_assert!(d.value() >= 0.0);
            }
        }
    }

    /// EMA stays within the observed range; persistence never exceeds the history.
    #[test]
    fn ema_bounded(values in prop::collection::vec(-0.01f64..0.01, 1..200), span in 1u32..500, th in -0.01f64..0.01) {
        let h: Vec<_> = values.iter().map(|&v| hourly(v)).collect();
        let e = stats::ema(&h, span).unwrap().rate().value();
        let lo = values.iter().cloned().fold(f64::INFINITY, f64::min);
        let hi = values.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
        prop_assert!(e >= lo - 1e-15 && e <= hi + 1e-15);
        let p = stats::persistence(&h, hourly(th));
        prop_assert!(p <= h.len());
        prop_assert!(h[h.len() - p..].iter().all(|r| r.rate().value() >= th));
        if p < h.len() { prop_assert!(h[h.len() - p - 1].rate().value() < th); }
    }

    /// Drawdown lies in [0, 1] for positive equity and is zero for a non-decreasing curve.
    #[test]
    fn drawdown_bounds(mut values in prop::collection::vec(1.0f64..1e6, 1..200)) {
        let eq: Vec<_> = values.iter().map(|&v| Usd::new(v).unwrap()).collect();
        let d = stats::drawdown(&eq).unwrap().value();
        prop_assert!((0.0..1.0).contains(&d));
        values.sort_by(f64::total_cmp);
        let eq: Vec<_> = values.iter().map(|&v| Usd::new(v).unwrap()).collect();
        prop_assert_eq!(stats::drawdown(&eq).unwrap().value(), 0.0);
    }

    /// Sharpe is invariant to scaling the series by a positive constant.
    #[test]
    fn sharpe_scale_invariant(values in prop::collection::vec(-0.01f64..0.01, 2..100), k in 0.1f64..10.0) {
        let a: Vec<_> = values.iter().map(|&v| hourly(v)).collect();
        let b: Vec<_> = values.iter().map(|&v| hourly(v * k)).collect();
        match (stats::sharpe(&a).unwrap(), stats::sharpe(&b).unwrap()) {
            (Some(x), Some(y)) => prop_assert!((x - y).abs() <= 1e-6 * x.abs().max(1.0)),
            (x, y) => prop_assert!(x.is_none() || y.is_none()),
        }
    }
}
