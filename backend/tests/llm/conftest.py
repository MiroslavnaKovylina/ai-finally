from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.db import Database, init_db
from app.market.cache import PriceCache
from app.market.clock import ManualClock
from app.market.models import BatchResult, DataRecency, PriceObservation
from app.market.symbols import SUPPORTED_SYMBOLS

STALE_AFTER_MS = 1000
START = datetime(2026, 1, 1, tzinfo=UTC)

SEED_PRICES: dict[str, Decimal] = {
    "AAPL": Decimal("190.00"),
    "GOOGL": Decimal("175.00"),
    "MSFT": Decimal("420.00"),
    "AMZN": Decimal("185.00"),
    "TSLA": Decimal("250.00"),
    "NVDA": Decimal("135.00"),
    "META": Decimal("500.00"),
    "JPM": Decimal("200.00"),
    "V": Decimal("275.00"),
    "NFLX": Decimal("650.00"),
}


class FakeState:
    """Structural ``app.state`` stand-in accepted by the services + orchestrator."""

    def __init__(self, db: Database, price_cache: PriceCache) -> None:
        self.db = db
        self.price_cache = price_cache


@pytest.fixture
async def db(tmp_path: object) -> AsyncIterator[Database]:
    handle = await init_db(str(tmp_path / "finally.db"))  # type: ignore[operator]
    try:
        yield handle
    finally:
        await handle.close()


@pytest.fixture
def state(db: Database) -> FakeState:
    """A ready-to-trade state: temp DB plus an all-available price cache."""
    clock = ManualClock(START)
    cache = PriceCache(SUPPORTED_SYMBOLS, STALE_AFTER_MS, clock)
    values = {
        symbol: PriceObservation(
            symbol=symbol,
            price=price,
            as_of=None,
            received_at=clock.now_utc(),
            source="test",
            recency=DataRecency.SIMULATED,
            vendor_kind="sim",
        )
        for symbol, price in SEED_PRICES.items()
    }
    cache.apply(BatchResult(values=values, missing=frozenset()))
    return FakeState(db, cache)
