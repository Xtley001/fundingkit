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

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Rate>()?;
    m.add_function(wrap_pyfunction!(to_interval, m)?)?;
    m.add("FundingkitError", m.py().get_type::<FundingkitError>())?;
    Ok(())
}
