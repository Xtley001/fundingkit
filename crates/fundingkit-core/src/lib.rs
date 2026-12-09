//! # fundingkit
//!
//! Funding-rate and carry math for perpetual futures. Pure functions, no I/O,
//! deterministic. Every rate carries the interval it applies to, so a 1h rate
//! can never be mistaken for an 8h one.
//!
//! ```
//! use fundingkit::{to_interval, Interval, Rate};
//!
//! let hourly = Rate::new(0.0001, Interval::parse("1h")?)?;
//! let eight_hourly = to_interval(hourly, Interval::parse("8h")?)?;
//! assert!((eight_hourly.value() - 0.0008).abs() < 1e-18);
//! assert_eq!(eight_hourly.interval().as_ms(), 28_800_000);
//! # Ok::<(), fundingkit::Error>(())
//! ```

#![forbid(unsafe_code)]

mod error;
mod interval;
mod rate;

pub use error::{Error, ErrorCode};
pub use interval::Interval;
pub use rate::{to_interval, Rate};
