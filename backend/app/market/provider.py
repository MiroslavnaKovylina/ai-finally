from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from .models import BatchResult, DailyBar, PriceObservation


class MarketDataError(Exception):
    """Base exception safe for service-layer handling."""


class MarketDataAuthenticationError(MarketDataError):
    pass


class MarketDataEntitlementError(MarketDataError):
    pass


class MarketDataRateLimitError(MarketDataError):
    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class MarketDataTransientError(MarketDataError):
    pass


class MarketDataProtocolError(MarketDataError):
    pass


class MarketDataProvider(Protocol):
    source: str

    async def get_latest(
        self, symbols: Sequence[str]
    ) -> BatchResult[PriceObservation]: ...

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]: ...

    async def aclose(self) -> None: ...

