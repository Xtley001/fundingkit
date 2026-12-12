use fundingkit::margin::*;
use pyo3::prelude::*;
fn adapt<T>(result: std::result::Result<T, fundingkit::Error>) -> PyResult<T> {
    result.map_err(|e| super::err(&e))
}
#[pyclass(frozen, module = "fundingkit.margin")]
pub struct HyperliquidMargin(MarginTable);
#[pymethods]
impl HyperliquidMargin {
    #[new]
    pub fn new(lower_bounds: Vec<f64>, max_leverages: Vec<f64>) -> PyResult<Self> {
        adapt(MarginTable::from_columns(&lower_bounds, &max_leverages)).map(Self)
    }

    pub fn maintenance(&self, notional: f64) -> PyResult<f64> {
        adapt((|| self.0.maintenance(Usd::new(notional)?))()).map(|v| v.value())
    }

    pub fn liquidation_price(&self, mark: f64, qty: f64, equity: f64) -> PyResult<Option<f64>> {
        adapt((|| {
            self.0
                .liquidation_price(Price::new(mark)?, SignedQty::new(qty)?, Usd::new(equity)?)
        })())
        .map(|v| v.map(Price::value))
    }

    pub fn liquidation_distance(&self, mark: f64, qty: f64, equity: f64) -> PyResult<Option<f64>> {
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

    pub fn required_perp_equity(
        &self,
        mark: f64,
        qty: f64,
        shock: f64,
        buffer: f64,
    ) -> PyResult<f64> {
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

    pub fn transfer(
        &self,
        required: f64,
        equity: f64,
        spot_cash: f64,
        withdrawable: f64,
    ) -> PyResult<f64> {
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
