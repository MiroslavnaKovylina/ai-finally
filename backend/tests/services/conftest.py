from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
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
    """Minimal ``app.state`` stand-in the services accept structurally."""

    def __init__(self, db: Database, price_cache: PriceCache) -> None:
        self.db = db
        self.price_cache = price_cache


def _observe(
    cache: PriceCache, clock: ManualClock, prices: Mapping[str, Decimal]
) -> None:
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
        for symbol, price in prices.items()
    }
    cache.apply(BatchResult(values=values, missing=frozenset()))


@pytest.fixture
async def db(tmp_path: object) -> AsyncIterator[Database]:
    handle = await init_db(str(tmp_path / "finally.db"))  # type: ignore[operator]
    try:
        yield handle
    finally:
        await handle.close()


CacheBuilder = Callable[..., tuple[PriceCache, ManualClock]]


@pytest.fixture
def build_cache() -> CacheBuilder:
    def _build(
        prices: Mapping[str, Decimal] | None = None,
    ) -> tuple[PriceCache, ManualClock]:
        clock = ManualClock(START)
        cache = PriceCache(SUPPORTED_SYMBOLS, STALE_AFTER_MS, clock)
        _observe(cache, clock, dict(prices) if prices is not None else SEED_PRICES)
        return cache, clock

    return _build


@pytest.fixture
def make_state(db: Database) -> Callable[[PriceCache], FakeState]:
    def _make(cache: PriceCache) -> FakeState:
        return FakeState(db, cache)

    return _make


@pytest.fixture
def set_price() -> Callable[[PriceCache, ManualClock, str, str], None]:
    def _set(cache: PriceCache, clock: ManualClock, symbol: str, price: str) -> None:
        _observe(cache, clock, {symbol: Decimal(price)})

    return _set


@pytest.fixture
def count_rows(db: Database) -> Callable[[str], Awaitable[int]]:
    async def _count(table: str) -> int:
        async with db.conn.execute(f"SELECT COUNT(*) FROM {table}") as cursor:
            row = await cursor.fetchone()
        assert row is not None
        return int(row[0])

    return _count
