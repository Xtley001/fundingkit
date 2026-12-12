use fundingkit::margin::*;
use wasm_bindgen::prelude::*;
fn adapt<T>(result: std::result::Result<T, fundingkit::Error>) -> Result<T, JsError> {
    result.map_err(|e| super::err(&e))
}
#[wasm_bindgen]
pub struct HyperliquidMargin(MarginTable);
#[wasm_bindgen]
impl HyperliquidMargin {
    #[wasm_bindgen(constructor)]
    pub fn new(lower_bounds: Vec<f64>, max_leverages: Vec<f64>) -> Result<Self, JsError> {
        adapt(MarginTable::from_columns(&lower_bounds, &max_leverages)).map(Self)
    }
    #[wasm_bindgen(js_name=maintenance)]
    pub fn maintenance(&self, notional: f64) -> Result<f64, JsError> {
        adapt((|| self.0.maintenance(Usd::new(notional)?))()).map(|v| v.value())
    }
    #[wasm_bindgen(js_name=liquidationPrice)]
    pub fn liquidation_price(
        &self,
        mark: f64,
        qty: f64,
        equity: f64,
    ) -> Result<Option<f64>, JsError> {
        adapt((|| {
            self.0
                .liquidation_price(Price::new(mark)?, SignedQty::new(qty)?, Usd::new(equity)?)
        })())
        .map(|v| v.map(Price::value))
    }
    #[wasm_bindgen(js_name=liquidationDistance)]
    pub fn liquidation_distance(
        &self,
        mark: f64,
        qty: f64,
        equity: f64,
    ) -> Result<Option<f64>, JsError> {
        adapt((|| {
            liquidation_distance(
                Price::new(mark)?,
                self.0.liquidation_price(
                    Price::new(mark)?,
                    SignedQty::new(qty)?,
                    Usd::new(equity)?,
                )?,
            )
        })())
        .map(|v| v.map(Fraction::value))
    }
    #[wasm_bindgen(js_name=requiredPerpEquity)]
    pub fn required_perp_equity(
        &self,
        mark: f64,
        qty: f64,
        shock: f64,
        buffer: f64,
    ) -> Result<f64, JsError> {
        adapt((|| {
            self.0.required_perp_equity(
                Price::new(mark)?,
                SignedQty::new(qty)?,
                Fraction::new(shock)?,
                Usd::new(buffer)?,
            )
        })())
        .map(|v| v.value())
    }
    #[wasm_bindgen(js_name=transfer)]
    pub fn transfer(
        &self,
        required: f64,
        equity: f64,
        spot_cash: f64,
        withdrawable: f64,
    ) -> Result<f64, JsError> {
        adapt((|| {
            transfer(
                Usd::new(required)?,
                Usd::new(equity)?,
                Usd::new(spot_cash)?,
                Usd::new(withdrawable)?,
            )
        })())
        .map(|v| v.value())
    }
}
