"""fundingkit: funding-rate and carry math for perpetual futures.

Every rate carries the interval it applies to, so a 1h rate can never be
mistaken for an 8h one::

    >>> import fundingkit as fk
    >>> fk.to_interval(fk.Rate(0.0001, "1h"), "8h")
    Rate(0.0008, "8h")
"""

from . import schema
from ._native import FundingkitError, Rate, to_interval

__all__ = ["FundingkitError", "Rate", "schema", "to_interval"]
