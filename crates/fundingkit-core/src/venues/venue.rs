use super::{binance, bybit, dydx, hyperliquid, okx, Terms};
use crate::{Error, Rate};

/// A settlement rule selected at runtime.
#[derive(Clone, Copy, Debug)]
pub enum Venue {
    Hyperliquid,
    Binance,
    Bybit,
    Okx,
    Dydx,
}

/// Hyperliquid deployer settings. Ordinary perpetuals use multiplier 1 and damper 0.0005.
#[derive(Clone, Copy, Debug)]
pub struct Adjustment {
    pub multiplier: f64,
    pub damper: f64,
}
impl Default for Adjustment {
    fn default() -> Self {
        Self {
            multiplier: 1.0,
            damper: 0.0005,
        }
    }
}

impl Venue {
    pub fn funding_rate(
        self,
        premium: f64,
        terms: Terms,
        adjustment: Option<Adjustment>,
    ) -> Result<Rate, Error> {
        match (self, adjustment) {
            (Self::Hyperliquid, settings) => {
                let a = settings.unwrap_or_default();
                hyperliquid::funding_rate(premium, terms, a.multiplier, a.damper)
            }
            (Self::Binance, None) => binance::funding_rate(premium, terms),
            (Self::Bybit, None) => bybit::funding_rate(premium, terms),
            (Self::Okx, None) => okx::funding_rate(premium, terms),
            (Self::Dydx, None) => dydx::funding_rate(premium, terms),
            (_, Some(_)) => Err(super::invalid("deployer parameters require Hyperliquid")),
        }
    }
    pub fn predict_next(
        self,
        samples: &[f64],
        start: u64,
        now: u64,
        terms: Terms,
        adjustment: Option<Adjustment>,
    ) -> Result<Rate, Error> {
        match (self, adjustment) {
            (Self::Hyperliquid, settings) => {
                let a = settings.unwrap_or_default();
                hyperliquid::predict_next(samples, start, now, terms, a.multiplier, a.damper)
            }
            (Self::Binance, None) => binance::predict_next(samples, start, now, terms),
            (Self::Bybit, None) => bybit::predict_next(samples, start, now, terms),
            (Self::Okx, None) => okx::predict_next(samples, start, now, terms),
            (Self::Dydx, None) => dydx::predict_next(samples, start, now, terms),
            (_, Some(_)) => Err(super::invalid("deployer parameters require Hyperliquid")),
        }
    }
}
