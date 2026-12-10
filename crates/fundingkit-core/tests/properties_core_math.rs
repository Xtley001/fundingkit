//! Property tests for the L2 core math (proptest).

use fundingkit::{
    annualize, annualize_history, breakeven_hours, deannualize, net_carry, normalize,
    round_trip_cost, spread, to_interval, walk_book, BookLevel, Bps, Fees, Interval, Method, Rate,
    RateUnit, Side,
};
use proptest::prelude::*;

fn rel_close(a: f64, b: f64, rel: f64) -> bool {
    a == b || (a - b).abs() <= rel * a.abs().max(b.abs())
}

/// Venue-realistic intervals: 1m .. 30d.
fn interval() -> impl Strategy<Value = Interval> {
    (1u64..=43_200).prop_map(|m| Interval::from_ms(m * 60_000).unwrap())
}

/// Realistic per-interval rates: ±5%.
fn small_rate() -> impl Strategy<Value = Rate> {
    (-0.05f64..0.05, interval()).prop_map(|(v, i)| Rate::new(v, i).unwrap())
}

fn hourly(v: f64) -> Rate {
    Rate::new(v, Interval::HOUR).unwrap()
}

fn fees() -> impl Strategy<Value = Fees> {
    (-1.0f64..5.0, 0.0f64..20.0)
        .prop_map(|(m, t)| Fees::new(Bps::new(m).unwrap(), Bps::new(t).unwrap()))
}

fn book() -> impl Strategy<Value = Vec<(f64, f64)>> {
    // strictly increasing price steps from 100, sizes 0.01..10
    proptest::collection::vec((0.01f64..1.0, 0.01f64..10.0), 1..20)
}

fn asks(steps: &[(f64, f64)]) -> Vec<BookLevel> {
    let mut p = 100.0;
    steps
        .iter()
        .map(|&(dp, size)| {
            let l = BookLevel { price: p, size };
            p += dp;
            l
        })
        .collect()
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(5_000))]

    #[test]
    fn normalize_scales_by_unit(v in -1e6f64..1e6, i in interval()) {
        prop_assert_eq!(normalize(v, RateUnit::Decimal, i).unwrap().value(), v);
        prop_assert_eq!(normalize(v, RateUnit::Percent, i).unwrap().value(), v / 100.0);
        prop_assert_eq!(normalize(v, RateUnit::Bps, i).unwrap().value(), v / 10_000.0);
        prop_assert_eq!(normalize(v, RateUnit::Bps, i).unwrap().interval(), i);
    }

    #[test]
    fn simple_annualize_is_to_interval_365d(r in small_rate()) {
        prop_assert_eq!(
            annualize(r, Method::Simple).unwrap(),
            to_interval(r, Interval::YEAR_365D).unwrap().value()
        );
    }

    #[test]
    fn deannualize_inverts_annualize(r in small_rate()) {
        for m in [Method::Simple, Method::Compound] {
            // compound may overflow for big rates on short intervals, or
            // approach -1.0, where 1 + a keeps too few digits to invert (a loss
                // of 99.9% has ~13 digits left; -1.0 itself has none)
            if let Ok(a) = annualize(r, m) {
                if a <= -0.999 {
                    continue;
                }
                let back = deannualize(a, m, r.interval()).unwrap();
                prop_assert_eq!(back.interval(), r.interval());
                // Inverting expm1(n·log1p(r)) loses ~n·ulp near -1; allow for it.
                prop_assert!(
                    (back.value() - r.value()).abs() <= 1e-12 * r.value().abs().max(1e-9),
                    "{:?} {:?} -> {} -> {}", m, r, a, back.value()
                );
            }
        }
    }

    #[test]
    fn compound_beats_simple_for_positive_rates(v in 1e-9f64..0.01, i in interval()) {
        let r = Rate::new(v, i).unwrap();
        // n >= 1 periods per year for every interval <= 365d
        if let Ok(c) = annualize(r, Method::Compound) {
            prop_assert!(c >= annualize(r, Method::Simple).unwrap() * (1.0 - 1e-12));
        }
    }

    #[test]
    fn annualize_is_monotone_in_rate(a in -0.01f64..0.01, b in -0.01f64..0.01, i in interval()) {
        let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
        for m in [Method::Simple, Method::Compound] {
            let (l, h) = (Rate::new(lo, i).unwrap(), Rate::new(hi, i).unwrap());
            if let (Ok(x), Ok(y)) = (annualize(l, m), annualize(h, m)) {
                prop_assert!(x <= y);
            }
        }
    }

    #[test]
    fn history_of_one_rate_repeated_is_annualize(r in small_rate(), k in 1usize..50) {
        let h = vec![r; k];
        for m in [Method::Simple, Method::Compound] {
            if let Ok(want) = annualize(r, m) {
                let got = annualize_history(&h, m).unwrap();
                prop_assert!(rel_close(got, want, 1e-12) || (got - want).abs() < 1e-300,
                    "{:?} k={} {} vs {}", m, k, got, want);
            }
        }
    }

    #[test]
    fn history_order_does_not_matter(mut rs in proptest::collection::vec(small_rate(), 1..30)) {
        for m in [Method::Simple, Method::Compound] {
            let a = annualize_history(&rs, m);
            rs.reverse();
            let b = annualize_history(&rs, m);
            if let (Ok(a), Ok(b)) = (a, b) {
                prop_assert!(rel_close(a, b, 1e-12) || (a - b).abs() < 1e-15);
            }
        }
    }

    #[test]
    fn round_trip_cost_is_linear_in_maker_fraction(legs in proptest::collection::vec(fees(), 1..5), f in 0.0f64..=1.0) {
        let all_taker = round_trip_cost(&legs, 0.0).unwrap();
        let all_maker = round_trip_cost(&legs, 1.0).unwrap();
        let mix = round_trip_cost(&legs, f).unwrap();
        let want = f * all_maker + (1.0 - f) * all_taker;
        prop_assert!((mix - want).abs() <= 1e-15);
        let taker: f64 = legs.iter().map(|l| l.taker.value()).sum();
        prop_assert!((all_taker - 2.0 * taker / 10_000.0).abs() <= 1e-15);
    }

    #[test]
    fn breakeven_is_monotone_in_cost_and_rate(v in 1e-7f64..0.01, c1 in 0.0f64..0.05, c2 in 0.0f64..0.05, k in 1.0f64..10.0) {
        let (lo, hi) = if c1 <= c2 { (c1, c2) } else { (c2, c1) };
        let r = hourly(v);
        let h_lo = breakeven_hours(r, lo).unwrap().unwrap();
        let h_hi = breakeven_hours(r, hi).unwrap().unwrap();
        prop_assert!(h_lo <= h_hi);
        // a higher rate never takes longer
        let faster = breakeven_hours(hourly(v * k), hi).unwrap().unwrap();
        prop_assert!(faster <= h_hi * (1.0 + 1e-15));
        // hours × hourly rate pays the cost back
        prop_assert!((h_hi * v - hi).abs() <= 1e-15 + 1e-12 * hi);
    }

    #[test]
    fn net_is_zero_at_breakeven(v in 1e-6f64..0.01, cost in 1e-5f64..0.02) {
        let r = hourly(v);
        let hours = breakeven_hours(r, cost).unwrap().unwrap();
        // whole minutes only (intervals are whole ms); compare against that hold
        let ms = (hours * 3_600_000.0).round().max(1.0);
        let hold = Interval::from_ms_f64(ms).unwrap();
        let c = net_carry(r, hold, cost, 1_000.0).unwrap();
        prop_assert!(rel_close(c.net, c.gross - c.fees, 1e-15) || c.net.abs() < 1e-12);
        // one ms of rounding at most: |net| <= rate per ms × notional
        prop_assert!(c.net.abs() <= v / 3_600_000.0 * 1_000.0 + 1e-9, "{:?}", c);
    }

    #[test]
    fn net_carry_scales_with_notional(r in small_rate(), hold in interval(), cost in -0.01f64..0.01, n in 0.0f64..1e7) {
        let one = net_carry(r, hold, cost, 1.0).unwrap();
        let many = net_carry(r, hold, cost, n).unwrap();
        prop_assert!(rel_close(many.gross, one.gross * n, 1e-15) || many.gross.abs() < 1e-300);
        prop_assert!(rel_close(many.fees, cost * n, 1e-15) || many.fees == 0.0);
        prop_assert_eq!(many.apr, one.apr);
    }

    #[test]
    fn spread_is_antisymmetric(a in small_rate(), b in small_rate()) {
        let ab = spread(a, b).unwrap();
        let ba = spread(b, a).unwrap();
        prop_assert_eq!(ab.value(), -ba.value());
        prop_assert_eq!(ab.interval(), a.interval().min(b.interval()));
        prop_assert_eq!(spread(a, a).unwrap().value(), 0.0);
    }

    #[test]
    fn walk_book_average_is_between_best_and_worst(steps in book(), frac in 0.001f64..1.0) {
        let levels = asks(&steps);
        let depth: f64 = levels.iter().map(|l| l.size).sum();
        let qty = depth * frac * (1.0 - 1e-9);
        let f = walk_book(&levels, Side::Buy, qty).unwrap();
        prop_assert!(f.avg_price >= levels[0].price * (1.0 - 1e-15));
        prop_assert!(f.avg_price <= f.worst_price * (1.0 + 1e-15));
        prop_assert!(f.slippage >= 0.0);
        // the same book mirrored as bids
        let bids: Vec<BookLevel> = levels.iter().map(|l| BookLevel { price: 1000.0 - l.price, size: l.size }).collect();
        let s = walk_book(&bids, Side::Sell, qty).unwrap();
        prop_assert!(s.avg_price <= bids[0].price * (1.0 + 1e-15));
        prop_assert!(s.avg_price >= s.worst_price * (1.0 - 1e-15));
        prop_assert!(s.slippage >= 0.0);
    }

    #[test]
    fn bigger_orders_fill_no_better(steps in book(), a in 0.001f64..1.0, b in 0.001f64..1.0) {
        let levels = asks(&steps);
        let depth: f64 = levels.iter().map(|l| l.size).sum();
        let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
        let small = walk_book(&levels, Side::Buy, depth * lo * (1.0 - 1e-9)).unwrap();
        let big = walk_book(&levels, Side::Buy, depth * hi * (1.0 - 1e-9)).unwrap();
        prop_assert!(big.avg_price >= small.avg_price * (1.0 - 1e-14));
        prop_assert!(big.worst_price >= small.worst_price);
    }
}
