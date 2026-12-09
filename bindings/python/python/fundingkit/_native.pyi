from typing import final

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
