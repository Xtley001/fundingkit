from collections.abc import Sequence
from typing import Literal, final

class FundingkitError(ValueError):
    code: str

@final
class Rate:
    """A funding rate: decimal fraction per interval (``Rate(0.0001, "1h")`` = 0.01% per hour)."""

    def __init__(self, value: float, interval: str | float, /) -> None: ...
    @property
    def value(self) -> float: ...
    @property
    def interval_ms(self) -> int: ...
    @property
    def interval(self) -> str: ...
    def __eq__(self, other: object) -> bool: ...

def to_interval(rate: Rate, interval: str | float, /) -> Rate:
    """Express ``rate`` per a different interval by linear scaling: 0.0001 per 1h -> 0.0008 per 8h."""

def normalize(value: float, unit: Literal["decimal", "percent", "bps"], interval: str | float, /) -> Rate:
    """Turn a quoted number into a Rate: ``normalize(0.01, "percent", "1h")`` is ``Rate(0.0001, "1h")``."""

def annualize(rate: Rate, method: Literal["simple", "compound"], /) -> float:
    """Annual rate of ``rate`` as a decimal: "simple" (APR) or "compound" (APY), 365-day year."""

def deannualize(annual: float, method: Literal["simple", "compound"], interval: str | float, /) -> Rate:
    """The per-``interval`` Rate whose annual rate is ``annual``."""

def annualize_history(rates: Sequence[Rate], method: Literal["simple", "compound"], /) -> float:
    """Realized annual rate of consecutive rates, each paid once over its own interval."""

@final
class Fees:
    """One market's fees per side traded, in basis points (negative = rebate)."""

    def __init__(self, maker_bps: float, taker_bps: float, /) -> None: ...
    @property
    def maker_bps(self) -> float: ...
    @property
    def taker_bps(self) -> float: ...
    def __eq__(self, other: object) -> bool: ...

def round_trip_cost(legs: Sequence[Fees], maker_fraction: float, /) -> float:
    """Cost of opening and closing every leg once, as a decimal of one leg's notional."""

@final
class Fill:
    """Result of walking an order book."""

    @property
    def avg_price(self) -> float: ...
    @property
    def worst_price(self) -> float: ...
    @property
    def slippage(self) -> float: ...

def walk_book(levels: Sequence[tuple[float, float]], side: Literal["buy", "sell"], qty: float, /) -> Fill:
    """Fill ``qty`` against one side of a book: ``levels`` is [(price, size), ...], best first."""

def breakeven_hours(rate: Rate, cost: float, /) -> float | None:
    """Hours until funding at ``rate`` pays back ``cost`` (decimal of notional); None if never."""

@final
class Carry:
    """Carry of a position, in the units of ``notional``."""

    @property
    def gross(self) -> float: ...
    @property
    def fees(self) -> float: ...
    @property
    def net(self) -> float: ...
    @property
    def apr(self) -> float: ...

def net_carry(rate: Rate, hold: str | float, cost: float, notional: float, /) -> Carry:
    """Carry of holding ``notional`` for ``hold`` at ``rate``, paying ``cost`` (decimal of notional) once."""

def spread(short_leg: Rate, long_leg: Rate, /) -> Rate:
    """Funding earned short ``short_leg`` and long ``long_leg``, per the shorter interval."""

@final
class FundingTerms:
    """Settlement terms for one symbol: explicit interval, eight-hour interest, and limits.

    ``floor``/``cap`` are fractions per settlement interval. ``multiplier`` and
    ``damper`` are Hyperliquid HIP-3 deployer settings and must be given together.
    """

    def __init__(
        self,
        interval: str | float,
        interest: float,
        floor: float,
        cap: float,
        multiplier: float | None = None,
        damper: float | None = None,
    ) -> None: ...

@final
class FundingVenue:
    """One venue's settlement rule. Sources and verification dates: docs/venues/."""

    def funding_rate(self, premium: float, terms: FundingTerms, /) -> Rate:
        """Settlement rate from the interval's aggregate (averaged) premium."""
    def predict_next(self, samples: Sequence[float], start_ms: int, now_ms: int, terms: FundingTerms, /) -> Rate:
        """Estimate settlement from the premium samples observed since ``start_ms``."""

@final
class _Venues:
    hyperliquid: FundingVenue
    binance: FundingVenue
    bybit: FundingVenue
    okx: FundingVenue
    dydx: FundingVenue

venues: _Venues

@final
class HyperliquidMargin:
    def __init__(self, lower_bounds: list[float], max_leverages: list[float]) -> None: ...
    def maintenance(self, notional: float) -> float: ...
    def liquidation_price(self, mark: float, qty: float, equity: float) -> float | None: ...
    def liquidation_distance(self, mark: float, qty: float, equity: float) -> float | None: ...
    def required_perp_equity(self, mark: float, qty: float, shock: float, buffer: float) -> float: ...
    def transfer(self, required: float, equity: float, spot_cash: float, withdrawable: float) -> float: ...

def ema(history: Sequence[Rate], span: int) -> Rate: ...
def persistence(history: Sequence[Rate], threshold: Rate) -> int: ...
def sharpe(history: Sequence[Rate]) -> float | None: ...
def regime(current: Rate, previous: Rate) -> list[str]: ...
def drawdown(equity: Sequence[float]) -> float: ...

def backtest_json(input: str) -> str: ...
def pnl_json(function: str, input: str) -> str: ...
def carry_json(name: str, input: str) -> str: ...
