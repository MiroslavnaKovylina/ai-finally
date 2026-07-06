from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.market.clock import ManualClock
from app.market.models import BatchResult, DataRecency, PriceObservation


@pytest.fixture
def start() -> datetime:
    return datetime(2026, 7, 6, 12, tzinfo=UTC)


@pytest.fixture
def clock(start: datetime) -> ManualClock:
    return ManualClock(start)


def observation(
    symbol: str,
    price: str,
    received_at: datetime,
    *,
    as_of: datetime | None = None,
) -> PriceObservation:
    return PriceObservation(
        symbol=symbol,
        price=Decimal(price),
        as_of=as_of or received_at,
        received_at=received_at,
        source="test",
        recency=DataRecency.UNKNOWN,
        vendor_kind="test",
    )


def batch(*items: PriceObservation, missing=()) -> BatchResult[PriceObservation]:
    return BatchResult(
        {item.symbol: item for item in items}, frozenset(missing)
    )

