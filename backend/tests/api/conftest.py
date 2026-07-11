from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import Database, init_db
from app.main import create_app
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


def _build_cache() -> PriceCache:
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
    return cache


@dataclass
class Api:
    client: AsyncClient
    db: Database
    cache: PriceCache


@pytest.fixture
async def api(tmp_path: object) -> AsyncIterator[Api]:
    """An ASGI test client with a temp DB and a fresh, all-available cache.

    ASGITransport does not run lifespan events, so ``app.state`` is populated
    here explicitly instead of by the real market-data startup.
    """
    db = await init_db(str(tmp_path / "finally.db"))  # type: ignore[operator]
    cache = _build_cache()
    app = create_app()
    app.state.db = db
    app.state.price_cache = cache
    app.state.llm_status = "mock"
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield Api(client=client, db=db, cache=cache)
    finally:
        await db.close()
