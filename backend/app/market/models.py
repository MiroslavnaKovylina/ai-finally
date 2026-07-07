from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Generic, Mapping, TypeVar

CENT = Decimal("0.01")


class DataRecency(StrEnum):
    REAL_TIME = "real_time"
    DELAYED = "delayed"
    END_OF_DAY = "end_of_day"
    SIMULATED = "simulated"
    UNKNOWN = "unknown"


def _validate_utc(value: datetime | None, name: str) -> None:
    if value is None:
        return
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{name} must be an aware UTC datetime")


@dataclass(frozen=True, slots=True)
class PriceObservation:
    symbol: str
    price: Decimal
    as_of: datetime | None
    received_at: datetime
    source: str
    recency: DataRecency
    vendor_kind: str

    def __post_init__(self) -> None:
        if not self.symbol or not self.source or not self.vendor_kind:
            raise ValueError("symbol, source, and vendor_kind are required")
        if self.price <= 0 or not self.price.is_finite():
            raise ValueError("price must be finite and positive")
        _validate_utc(self.as_of, "as_of")
        _validate_utc(self.received_at, "received_at")


@dataclass(frozen=True, slots=True)
class DailyBar:
    symbol: str
    trading_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    vwap: Decimal | None
    as_of: datetime
    source: str
    recency: DataRecency
    adjusted: bool

    def __post_init__(self) -> None:
        prices = (self.open, self.high, self.low, self.close)
        if any(value <= 0 or not value.is_finite() for value in prices):
            raise ValueError("OHLC values must be finite and positive")
        if self.low > min(self.open, self.close) or self.high < max(
            self.open, self.close
        ):
            raise ValueError("invalid OHLC range")
        if self.volume is not None and (not self.volume.is_finite() or self.volume < 0):
            raise ValueError("volume must be finite and non-negative")
        if self.vwap is not None and (
            not self.vwap.is_finite()
            or self.vwap <= 0
            or not self.low <= self.vwap <= self.high
        ):
            raise ValueError("vwap must be finite, positive, and within the bar")
        _validate_utc(self.as_of, "as_of")


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class BatchResult(Generic[T]):
    values: Mapping[str, T]
    missing: frozenset[str]

    def __post_init__(self) -> None:
        if self.missing.intersection(self.values):
            raise ValueError("a symbol cannot be both present and missing")
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))
        object.__setattr__(self, "missing", frozenset(self.missing))

    @property
    def complete(self) -> bool:
        return not self.missing
