use super::Rate;
use fundingkit::venues::{Adjustment, Terms, Venue};
use pyo3::prelude::*;

#[pyclass(frozen, module = "fundingkit")]
pub struct FundingTerms {
    terms: Terms,
    adjustment: Option<Adjustment>,
}
#[pymethods]
impl FundingTerms {
    #[new]
    #[pyo3(signature=(interval,interest,floor,cap,multiplier=None,damper=None))]
    fn new(
        interval: &Bound<'_, PyAny>,
        interest: f64,
        floor: f64,
        cap: f64,
        multiplier: Option<f64>,
        damper: Option<f64>,
    ) -> PyResult<Self> {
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

#[pyclass(frozen, module = "fundingkit")]
pub struct FundingVenue(Venue);
#[pymethods]
impl FundingVenue {
    fn funding_rate(&self, premium: f64, terms: &FundingTerms) -> PyResult<Rate> {
        self.0
            .funding_rate(premium, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }

    fn predict_next(
        &self,
        samples: Vec<f64>,
        start_ms: u64,
        now_ms: u64,
        terms: &FundingTerms,
    ) -> PyResult<Rate> {
        self.0
            .predict_next(&samples, start_ms, now_ms, terms.terms, terms.adjustment)
            .map(Rate)
            .map_err(|e| super::err(&e))
    }
}

pub(super) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<FundingTerms>()?;
    m.add_class::<FundingVenue>()?;
    let venues = PyModule::new(m.py(), "venues")?;
    venues.add(
        "hyperliquid",
        Py::new(m.py(), FundingVenue(Venue::Hyperliquid))?,
    )?;
    venues.add("binance", Py::new(m.py(), FundingVenue(Venue::Binance))?)?;
    venues.add("bybit", Py::new(m.py(), FundingVenue(Venue::Bybit))?)?;
    venues.add("okx", Py::new(m.py(), FundingVenue(Venue::Okx))?)?;
    venues.add("dydx", Py::new(m.py(), FundingVenue(Venue::Dydx))?)?;
    m.add_submodule(&venues)
}
