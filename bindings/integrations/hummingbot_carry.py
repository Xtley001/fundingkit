"""Read a ready connector's public funding quote without submitting orders."""

from typing import Protocol, SupportsFloat

import fundingkit as fk


class FundingInfo(Protocol):
    @property
    def rate(self) -> SupportsFloat: ...


class PerpetualConnector(Protocol):
    def get_funding_info(self, trading_pair: str) -> FundingInfo: ...


def hourly_funding(connector: PerpetualConnector, trading_pair: str, interval_ms: int) -> float:
    """Convert the pair's decimal rate per settlement to a decimal hourly rate."""
    info = connector.get_funding_info(trading_pair)
    return fk.to_interval(fk.Rate(float(info.rate), interval_ms), "1h").value
