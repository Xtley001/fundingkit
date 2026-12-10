use std::fmt;

/// Stable, machine-readable error kind. Bindings expose it as the prefix of
/// the error message (`"<code>: <detail>"`), and the parity runner compares
/// it across runtimes.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ErrorCode {
    /// An interval string or millisecond count is not valid.
    InvalidInterval,
    /// A rate value is NaN or infinite.
    NonFiniteRate,
    /// The result is too large to represent as a finite `f64`.
    Overflow,
    /// An argument is outside its documented domain (non-finite amount,
    /// fraction outside 0..=1, unknown method name, unsorted book, …).
    InvalidArgument,
    /// The order book does not hold enough size to fill the quantity.
    InsufficientLiquidity,
}

impl ErrorCode {
    /// The code as a snake_case string, identical in every language binding.
    pub const fn as_str(self) -> &'static str {
        match self {
            ErrorCode::InvalidInterval => "invalid_interval",
            ErrorCode::NonFiniteRate => "non_finite_rate",
            ErrorCode::Overflow => "overflow",
            ErrorCode::InvalidArgument => "invalid_argument",
            ErrorCode::InsufficientLiquidity => "insufficient_liquidity",
        }
    }
}

/// Error returned by fallible fundingkit functions.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error {
    code: ErrorCode,
    detail: String,
}

impl Error {
    /// An error of kind `code`. Bindings use this for input they reject before
    /// reaching the core (e.g. a boolean passed as an interval).
    pub fn new(code: ErrorCode, detail: impl Into<String>) -> Self {
        Self {
            code,
            detail: detail.into(),
        }
    }

    /// The machine-readable kind of this error.
    pub fn code(&self) -> ErrorCode {
        self.code
    }

    /// Human-readable detail, without the code prefix.
    pub fn detail(&self) -> &str {
        &self.detail
    }
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.code.as_str(), self.detail)
    }
}

impl std::error::Error for Error {}
