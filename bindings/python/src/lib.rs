//! Python bindings: `fundingkit._native`, re-exported by `fundingkit/__init__.py`.

use fundingkit::{Error, ErrorCode, Interval};
use pyo3::create_exception;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBool, PyFloat, PyInt, PyString};

create_exception!(
    fundingkit,
    FundingkitError,
    PyValueError,
    "Error raised by fundingkit. `code` is a stable snake_case kind."
);

fn err(e: &Error) -> PyErr {
    Python::attach(|py| {
        let exc = FundingkitError::new_err(e.to_string());
        let _ = exc.value(py).setattr("code", e.code().as_str());
        exc
    })
}

fn not_an_interval(type_name: &str) -> Error {
    Error::new(
        ErrorCode::InvalidInterval,
        format!("interval must be a string like \"8h\" or whole ms, got {type_name}"),
    )
}

/// Accept an interval as a string (`"8h"`) or a whole number of milliseconds.
fn interval(obj: &Bound<'_, PyAny>) -> PyResult<Interval> {
    let r = if obj.is_instance_of::<PyBool>() {
        Err(not_an_interval("bool"))
    } else if let Ok(s) = obj.cast::<PyString>() {
        Interval::parse(&s.to_cow()?)
    } else if obj.is_instance_of::<PyInt>() {
        match obj.extract::<u64>() {
            Ok(ms) => Interval::from_ms(ms),
            Err(_) => Interval::from_ms(0),
        }
    } else if obj.is_instance_of::<PyFloat>() {
        Interval::from_ms_f64(obj.extract::<f64>()?)
    } else {
        Err(not_an_interval(&obj.get_type().name()?.to_cow()?))
    };
    r.map_err(|e| err(&e))
}

/// A funding rate: decimal fraction per interval (`Rate(0.0001, "1h")` = 0.01% per hour).
#[pyclass(frozen, eq, module = "fundingkit")]
#[derive(Clone, Copy, PartialEq)]
struct Rate(fundingkit::Rate);

#[pymethods]
impl Rate {
    #[new]
    fn new(value: f64, interval_: &Bound<'_, PyAny>) -> PyResult<Self> {
        fundingkit::Rate::new(value, interval(interval_)?)
            .map(Rate)
            .map_err(|e| err(&e))
    }

    /// Decimal rate per `interval_ms`.
    #[getter]
    fn value(&self) -> f64 {
        self.0.value()
    }

    /// The interval the rate applies to, in milliseconds.
    #[getter]
    fn interval_ms(&self) -> u64 {
        self.0.interval().as_ms()
    }

    /// The interval as a short string, e.g. "8h".
    #[getter]
    fn interval(&self) -> String {
        self.0.interval().to_string()
    }

    fn __repr__(&self) -> String {
        format!("Rate({:?}, \"{}\")", self.0.value(), self.0.interval())
    }
}

/// Express `rate` per a different interval by linear scaling: 0.0001 per 1h -> 0.0008 per 8h.
#[pyfunction]
fn to_interval(rate: &Rate, interval_: &Bound<'_, PyAny>) -> PyResult<Rate> {
    fundingkit::to_interval(rate.0, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

fn rate_unit(s: &str) -> PyResult<fundingkit::RateUnit> {
    fundingkit::RateUnit::parse(s).map_err(|e| err(&e))
}

fn method(s: &str) -> PyResult<fundingkit::Method> {
    fundingkit::Method::parse(s).map_err(|e| err(&e))
}

/// Turn a quoted number into a Rate: `normalize(0.01, "percent", "1h")` is `Rate(0.0001, "1h")`.
#[pyfunction]
fn normalize(value: f64, unit: &str, interval_: &Bound<'_, PyAny>) -> PyResult<Rate> {
    let unit = rate_unit(unit)?;
    fundingkit::normalize(value, unit, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

/// Annual rate of `rate` as a decimal; `method` is "simple" (APR) or "compound" (APY).
#[pyfunction]
fn annualize(rate: &Rate, method_: &str) -> PyResult<f64> {
    fundingkit::annualize(rate.0, method(method_)?).map_err(|e| err(&e))
}

/// The per-`interval` Rate whose annual rate is `annual`.
#[pyfunction]
fn deannualize(annual: f64, method_: &str, interval_: &Bound<'_, PyAny>) -> PyResult<Rate> {
    let m = method(method_)?;
    fundingkit::deannualize(annual, m, interval(interval_)?)
        .map(Rate)
        .map_err(|e| err(&e))
}

/// Realized annual rate of consecutive rates, each paid once over its own interval.
#[pyfunction]
fn annualize_history(rates: Vec<PyRef<'_, Rate>>, method_: &str) -> PyResult<f64> {
    let rates: Vec<fundingkit::Rate> = rates.iter().map(|r| r.0).collect();
    fundingkit::annualize_history(&rates, method(method_)?).map_err(|e| err(&e))
}

/// One market's fees per side traded, in basis points (negative = rebate).
#[pyclass(frozen, eq, module = "fundingkit")]
#[derive(Clone, Copy, PartialEq)]
struct Fees(fundingkit::Fees);

#[pymethods]
impl Fees {
    #[new]
    fn new(maker_bps: f64, taker_bps: f64) -> PyResult<Self> {
        let bps = |v| fundingkit::Bps::new(v).map_err(|e| err(&e));
        Ok(Fees(fundingkit::Fees::new(
            bps(maker_bps)?,
            bps(taker_bps)?,
        )))
    }

    #[getter]
    fn maker_bps(&self) -> f64 {
        self.0.maker.value()
    }

    #[getter]
    fn taker_bps(&self) -> f64 {
        self.0.taker.value()
    }

    fn __repr__(&self) -> String {
        format!(
            "Fees(maker_bps={:?}, taker_bps={:?})",
            self.0.maker.value(),
            self.0.taker.value()
        )
    }
}

/// Cost of opening and closing every leg once, as a decimal of one leg's notional.
#[pyfunction]
fn round_trip_cost(legs: Vec<PyRef<'_, Fees>>, maker_fraction: f64) -> PyResult<f64> {
    let legs: Vec<fundingkit::Fees> = legs.iter().map(|l| l.0).collect();
    fundingkit::round_trip_cost(&legs, maker_fraction).map_err(|e| err(&e))
}

/// Result of walking an order book.
#[pyclass(frozen, module = "fundingkit")]
struct Fill(fundingkit::Fill);

#[pymethods]
impl Fill {
    /// Volume-weighted average fill price.
    #[getter]
    fn avg_price(&self) -> f64 {
        self.0.avg_price
    }
    /// Price of the last level touched.
    #[getter]
    fn worst_price(&self) -> f64 {
        self.0.worst_price
    }
    /// How much worse than the best price the average is, as a decimal (>= 0).
    #[getter]
    fn slippage(&self) -> f64 {
        self.0.slippage
    }
    fn __repr__(&self) -> String {
        format!(
            "Fill(avg_price={:?}, worst_price={:?}, slippage={:?})",
            self.0.avg_price, self.0.worst_price, self.0.slippage
        )
    }
}

/// Fill `qty` against one side of a book: `levels` is [(price, size), ...], best first.
#[pyfunction]
fn walk_book(levels: Vec<(f64, f64)>, side: &str, qty: f64) -> PyResult<Fill> {
    let side = fundingkit::Side::parse(side).map_err(|e| err(&e))?;
    let levels: Vec<fundingkit::BookLevel> = levels
        .into_iter()
        .map(|(price, size)| fundingkit::BookLevel { price, size })
        .collect();
    fundingkit::walk_book(&levels, side, qty)
        .map(Fill)
        .map_err(|e| err(&e))
}

/// Hours until funding at `rate` pays back `cost` (decimal of notional); None if never.
#[pyfunction]
fn breakeven_hours(rate: &Rate, cost: f64) -> PyResult<Option<f64>> {
    fundingkit::breakeven_hours(rate.0, cost).map_err(|e| err(&e))
}

/// Carry of a position, in the units of `notional`.
#[pyclass(frozen, module = "fundingkit")]
struct Carry(fundingkit::Carry);

#[pymethods]
impl Carry {
    /// Funding earned over the hold.
    #[getter]
    fn gross(&self) -> f64 {
        self.0.gross
    }
    /// Trading costs.
    #[getter]
    fn fees(&self) -> f64 {
        self.0.fees
    }
    /// gross - fees.
    #[getter]
    fn net(&self) -> f64 {
        self.0.net
    }
    /// Net return as a simple annual rate (APR), decimal.
    #[getter]
    fn apr(&self) -> f64 {
        self.0.apr
    }
    fn __repr__(&self) -> String {
        let c = self.0;
        format!(
            "Carry(gross={:?}, fees={:?}, net={:?}, apr={:?})",
            c.gross, c.fees, c.net, c.apr
        )
    }
}

/// Carry of holding `notional` for `hold` at `rate`, paying `cost` (decimal of notional) once.
#[pyfunction]
fn net_carry(rate: &Rate, hold: &Bound<'_, PyAny>, cost: f64, notional: f64) -> PyResult<Carry> {
    fundingkit::net_carry(rate.0, interval(hold)?, cost, notional)
        .map(Carry)
        .map_err(|e| err(&e))
}

/// Funding earned short `short_leg` and long `long_leg`, per the shorter interval.
#[pyfunction]
fn spread(short_leg: &Rate, long_leg: &Rate) -> PyResult<Rate> {
    fundingkit::spread(short_leg.0, long_leg.0)
        .map(Rate)
        .map_err(|e| err(&e))
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    venue_api::register(m)?;
    m.add_class::<margin_api::HyperliquidMargin>()?;
    m.add_class::<Rate>()?;
    m.add_class::<Fees>()?;
    m.add_class::<Fill>()?;
    m.add_class::<Carry>()?;
    for f in [
        wrap_pyfunction!(stats_api::ema, m)?,
        wrap_pyfunction!(stats_api::persistence, m)?,
        wrap_pyfunction!(stats_api::sharpe, m)?,
        wrap_pyfunction!(stats_api::regime, m)?,
        wrap_pyfunction!(stats_api::drawdown, m)?,
        wrap_pyfunction!(backtest_json, m)?,
        wrap_pyfunction!(pnl_json, m)?,
        wrap_pyfunction!(carry_json, m)?,
        wrap_pyfunction!(to_interval, m)?,
        wrap_pyfunction!(normalize, m)?,
        wrap_pyfunction!(annualize, m)?,
        wrap_pyfunction!(deannualize, m)?,
        wrap_pyfunction!(annualize_history, m)?,
        wrap_pyfunction!(round_trip_cost, m)?,
        wrap_pyfunction!(walk_book, m)?,
        wrap_pyfunction!(breakeven_hours, m)?,
        wrap_pyfunction!(net_carry, m)?,
        wrap_pyfunction!(spread, m)?,
    ] {
        m.add_function(f)?;
    }
    m.add("FundingkitError", m.py().get_type::<FundingkitError>())?;
    Ok(())
}

mod venue_api;

mod margin_api;
mod stats_api;

#[pyfunction]
fn backtest_json(input: &str) -> PyResult<String> {
    fundingkit::backtest::backtest_json(input).map_err(|e| err(&e))
}

#[pyfunction]
fn carry_json(name: &str, input: &str) -> PyResult<String> {
    fundingkit::carry::carry_json(name, input).map_err(|e| err(&e))
}

#[pyfunction]
fn pnl_json(function: &str, input: &str) -> PyResult<String> {
    fundingkit::pnl::pnl_json(function, input).map_err(|e| err(&e))
}
