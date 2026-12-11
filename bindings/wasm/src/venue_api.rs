use wasm_bindgen::prelude::*;
type WasmResult<T> = Result<T, JsError>;
use super::Rate;
use fundingkit::venues::{Adjustment, Terms, Venue};

#[wasm_bindgen]
pub struct FundingTerms {
    terms: Terms,
    adjustment: Option<Adjustment>,
}
#[wasm_bindgen]
impl FundingTerms {
    #[wasm_bindgen(constructor)]
    pub fn new(
        interval: &JsValue,
        interest: f64,
        floor: f64,
        cap: f64,
        multiplier: Option<f64>,
        damper: Option<f64>,
    ) -> WasmResult<Self> {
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

#[wasm_bindgen]
pub struct FundingVenue(Venue);
#[wasm_bindgen]
impl FundingVenue {
    #[wasm_bindgen(js_name=fundingRate)]
    pub fn funding_rate(&self, premium: f64, terms: &FundingTerms) -> WasmResult<Rate> {
        self.0
            .funding_rate(premium, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }
    #[wasm_bindgen(js_name=predictNext)]
    pub fn predict_next(
        &self,
        samples: Vec<f64>,
        start_ms: f64,
        now_ms: f64,
        terms: &FundingTerms,
    ) -> WasmResult<Rate> {
        let start_ms = timestamp(start_ms)?;
        let now_ms = timestamp(now_ms)?;
        self.0
            .predict_next(&samples, start_ms, now_ms, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }
}
fn timestamp(v: f64) -> WasmResult<u64> {
    if !(0.0..=9_007_199_254_740_991.0).contains(&v) || v.fract() != 0.0 {
        return Err(super::err(&fundingkit::Error::new(
            fundingkit::ErrorCode::InvalidArgument,
            "timestamp must be non-negative safe integer milliseconds",
        )));
    }
    Ok(v as u64)
}
#[wasm_bindgen(js_name=venues)]
pub struct Venues;
#[wasm_bindgen(js_class=venues)]
impl Venues {
    #[wasm_bindgen(getter)]
    pub fn hyperliquid() -> FundingVenue {
        FundingVenue(Venue::Hyperliquid)
    }
    #[wasm_bindgen(getter)]
    pub fn binance() -> FundingVenue {
        FundingVenue(Venue::Binance)
    }
    #[wasm_bindgen(getter)]
    pub fn bybit() -> FundingVenue {
        FundingVenue(Venue::Bybit)
    }
    #[wasm_bindgen(getter)]
    pub fn okx() -> FundingVenue {
        FundingVenue(Venue::Okx)
    }
    #[wasm_bindgen(getter)]
    pub fn dydx() -> FundingVenue {
        FundingVenue(Venue::Dydx)
    }
}
