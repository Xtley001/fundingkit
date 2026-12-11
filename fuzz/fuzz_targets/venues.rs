#![no_main]
use fundingkit::{
    venues::{self, Terms},
    Interval,
};
use libfuzzer_sys::fuzz_target;

fuzz_target!(|data: &[u8]| {
    let Some((&mode, bytes)) = data.split_first() else {
        return;
    };
    let mut words = bytes
        .chunks_exact(8)
        .map(|b| u64::from_le_bytes(b.try_into().unwrap()));
    let bits = words.next().unwrap_or_default();
    let interval = match mode % 4 {
        0 => Interval::HOUR,
        1 => Interval::EIGHT_HOURS,
        2 => match Interval::from_ms(bits) {
            Ok(x) => x,
            Err(_) => return,
        },
        _ => match std::str::from_utf8(bytes)
            .ok()
            .and_then(|s| Interval::parse(s).ok())
        {
            Some(x) => x,
            None => return,
        },
    };
    let terms = if mode & 4 == 0 {
        Terms {
            interval,
            interest: 0.0001,
            floor: -0.005,
            cap: 0.005,
        }
    } else {
        Terms {
            interval,
            interest: f64::from_bits(words.next().unwrap_or_default()),
            floor: f64::from_bits(words.next().unwrap_or_default()),
            cap: f64::from_bits(words.next().unwrap_or_default()),
        }
    };
    let mut samples = vec![f64::from_bits(bits)];
    samples.extend(words.map(f64::from_bits));
    let now = if mode & 8 == 0 {
        interval.as_ms()
    } else {
        bits
    };
    let results = [
        venues::hyperliquid::predict_next(&samples, 0, now, terms, 1.0, 0.0005),
        venues::binance::predict_next(&samples, 0, now, terms),
        venues::okx::predict_next(&samples, 0, now, terms),
        venues::bybit::predict_next(&samples, 0, now, terms),
        venues::dydx::predict_next(&samples, 0, now, terms),
    ];
    for rate in results.into_iter().flatten() {
        assert!(
            rate.value().is_finite() && rate.value() >= terms.floor && rate.value() <= terms.cap
        );
        assert_eq!(rate.interval(), interval);
    }
});
