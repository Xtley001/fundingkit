#![no_main]

use libfuzzer_sys::fuzz_target;

fuzz_target!(|text: &str| {
    if let Ok(interval) = fundingkit::Interval::parse(text) {
        assert_eq!(fundingkit::Interval::parse(&interval.to_string()), Ok(interval));
    }
});
