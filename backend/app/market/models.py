from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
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
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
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
        _validate_utc(self.as_of, "as_of")


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class BatchResult(Generic[T]):
    values: Mapping[str, T]
    missing: frozenset[str]

    def __post_init__(self) -> None:
        if self.missing.intersection(self.values):
            raise ValueError("a symbol cannot be both present and missing")

    @property
    def complete(self) -> bool:
        return not self.missing

