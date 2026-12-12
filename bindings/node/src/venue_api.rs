use super::Rate;
use fundingkit::venues::{Adjustment, Terms, Venue};
use napi::bindgen_prelude::*;
use napi_derive::napi;

#[napi]
pub struct FundingTerms {
    terms: Terms,
    adjustment: Option<Adjustment>,
}
#[napi]
impl FundingTerms {
    #[napi(constructor)]
    pub fn new(
        #[napi(ts_arg_type = "string | number")] interval: Either3<String, f64, Unknown<'_>>,
        interest: f64,
        floor: f64,
        cap: f64,
        multiplier: Option<f64>,
        damper: Option<f64>,
    ) -> Result<Self> {
        let adjustment = match (multiplier, damper) {
            (Some(multiplier), Some(damper)) => Some(Adjustment { multiplier, damper }),
            (None, None) => None,
            _ => {
                return Err(super::err(&fundingkit::Error::new(
                    fundingkit::ErrorCode::InvalidArgument,
                    "provide both multiplier and damper",
                )))
            }
        };
        Ok(Self {
            terms: Terms {
                interval: super::interval(interval)?,
                interest,
                floor,
                cap,
            },
            adjustment,
        })
    }
}

#[napi]
pub struct FundingVenue(Venue);
#[napi]
impl FundingVenue {
    #[napi]
    pub fn funding_rate(&self, premium: f64, terms: &FundingTerms) -> Result<Rate> {
        self.0
            .funding_rate(premium, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }
    #[napi]
    pub fn predict_next(
        &self,
        samples: Vec<f64>,
        start_ms: f64,
        now_ms: f64,
        terms: &FundingTerms,
    ) -> Result<Rate> {
        let start_ms = timestamp(start_ms)?;
        let now_ms = timestamp(now_ms)?;
        self.0
            .predict_next(&samples, start_ms, now_ms, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }
}
fn timestamp(v: f64) -> Result<u64> {
    if !(0.0..=9_007_199_254_740_991.0).contains(&v) || v.fract() != 0.0 {
        return Err(super::err(&fundingkit::Error::new(
            fundingkit::ErrorCode::InvalidArgument,
            "timestamp must be non-negative safe integer milliseconds",
        )));
    }
    Ok(v as u64)
}
#[cfg(not(test))]
#[napi(module_exports)]
pub fn register_venues(mut exports: Object, env: Env) -> Result<()> {
    let mut venues = Object::new(&env)?;
    venues.set_named_property("hyperliquid", FundingVenue(Venue::Hyperliquid))?;
    venues.set_named_property("binance", FundingVenue(Venue::Binance))?;
    venues.set_named_property("bybit", FundingVenue(Venue::Bybit))?;
    venues.set_named_property("okx", FundingVenue(Venue::Okx))?;
    venues.set_named_property("dydx", FundingVenue(Venue::Dydx))?;
    exports.set_named_property("venues", venues)
}
