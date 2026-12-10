#![no_main]

//! Arbitrary f64s and intervals through every L2 function: no panics, and every
//! `Ok` result is finite.

use fundingkit::*;
use libfuzzer_sys::fuzz_target;

fn floats(data: &[u8]) -> Vec<f64> {
    data.chunks_exact(8)
        .map(|c| f64::from_le_bytes(c.try_into().unwrap()))
        .collect()
}

fuzz_target!(|data: &[u8]| {
    let x = floats(data);
    if x.len() < 6 {
        return;
    }
    let iv = |v: f64| Interval::from_ms((v.to_bits() % (1 << 40)).max(1)).unwrap();
    let (a, b) = (iv(x[4]), iv(x[5]));
    let finite = |v: f64| assert!(v.is_finite(), "{v}");
    let Ok(r) = Rate::new(x[0], a) else { return };
    for m in [Method::Simple, Method::Compound] {
        if let Ok(v) = annualize(r, m) {
            finite(v);
        }
        if let Ok(v) = deannualize(x[1], m, b) {
            finite(v.value());
        }
        let hist: Vec<Rate> = x
            .iter()
            .filter_map(|&v| Rate::new(v, a).ok())
            .collect();
        if let Ok(v) = annualize_history(&hist, m) {
            finite(v);
        }
    }
    for u in [RateUnit::Decimal, RateUnit::Percent, RateUnit::Bps] {
        let _ = normalize(x[1], u, b);
    }
    if let (Ok(m), Ok(t)) = (Bps::new(x[1]), Bps::new(x[2])) {
        if let Ok(v) = round_trip_cost(&[Fees::new(m, t)], x[3]) {
            finite(v);
        }
    }
    let levels: Vec<BookLevel> = x
        .chunks_exact(2)
        .map(|p| BookLevel { price: p[0], size: p[1] })
        .collect();
    for side in [Side::Buy, Side::Sell] {
        if let Ok(f) = walk_book(&levels, side, x[3]) {
            finite(f.avg_price);
            assert!(f.slippage >= 0.0);
        }
    }
    if let Ok(Some(h)) = breakeven_hours(r, x[1]) {
        assert!(h.is_finite() && h >= 0.0);
    }
    if let Ok(c) = net_carry(r, b, x[1], x[2]) {
        [c.gross, c.fees, c.net, c.apr].into_iter().for_each(finite);
    }
    if let Ok(Ok(s)) = Rate::new(x[1], b).map(|l| spread(r, l)) {
        finite(s.value());
    }
});
