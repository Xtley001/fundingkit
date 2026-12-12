"""Adapter for a synchronous ccxt exchange, using its loaded market identifiers."""

import time
from typing import Any

from .._native import normalize
from ..schema import FundingRate


def _spacing(later: int, earlier: int) -> int:
    return round((later - earlier) / 60000) * 60000


class _Bridge:
    def __init__(self, exchange: Any):
        self.exchange = exchange

    def _record(self, item: dict[str, Any], interval: str | int, predicted: bool) -> FundingRate:
        market = self.exchange.market(item["symbol"])
        rate = normalize(item["fundingRate"], "decimal", interval)
        stamp = item.get("timestamp")
        if stamp is None and predicted:
            stamp = int(item.get("info", {}).get("ts") or time.time_ns() // 1_000_000)
        return FundingRate.from_dict(
            {
                "venue": self.exchange.id,
                "symbol": market["id"],
                "base": market["base"],
                "quote": market["quote"],
                "timestamp": stamp,
                "rate": rate.value,
                "intervalMs": rate.interval_ms,
                "predicted": predicted,
                "nextFundingTime": item.get("fundingTimestamp") if predicted else None,
                "markPrice": item.get("markPrice"),
                "indexPrice": item.get("indexPrice"),
                "interestRate": item.get("interestRate"),
            }
        )

    def current_rates(self, symbol: str | None = None) -> list[FundingRate]:
        if symbol:
            items = [self.exchange.fetch_funding_rate(symbol)]
        else:
            items = self.exchange.fetch_funding_rates().values()
        result: list[FundingRate] = []
        for item in items:
            interval = item.get("interval")
            if not interval:
                latest = self.exchange.fetch_funding_rate_history(item["symbol"], limit=2)
                target = item.get("fundingTimestamp")
                prior = [x["timestamp"] for x in latest if target and x["timestamp"] < target]
                if not prior or target is None:
                    raise ValueError(f"unknown funding interval for {item['symbol']}")
                interval = _spacing(target, max(prior))
            result.append(self._record(item, interval, True))
        return result

    funding_rates = current_rates

    def history(self, symbol: str, start: int, end: int) -> list[FundingRate]:
        if start >= end:
            return []
        cursor = max(0, start - 2 * 86_400_000)
        items: dict[int, dict[str, Any]] = {}
        while cursor < end:
            page = self.exchange.fetch_funding_rate_history(symbol, since=cursor, limit=100)
            if not page:
                break
            for x in page:
                items[x["timestamp"]] = x
            last = max(x["timestamp"] for x in page)
            if last < cursor:
                raise ValueError("ccxt funding history cursor stalled")
            cursor = last + 1
        result: list[FundingRate] = []
        previous = None
        for t, x in sorted(items.items()):
            if start <= t < end:
                interval = x.get("interval") or (previous is not None and _spacing(t, previous))
                if not interval:
                    raise ValueError(f"missing funding interval for {symbol} at {t}")
                result.append(self._record(x, interval, False))
            previous = t
        return result


def from_ccxt(exchange: Any) -> _Bridge:
    return _Bridge(exchange)
