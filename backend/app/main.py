from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.health import router as health_router
from .api.stream import router as stream_router
from .market.cache import PriceCache
from .market.clock import SystemClock
from .market.config import MarketDataSettings
from .market.factory import build_market_provider
from .market.service import MarketDataService
from .market.symbols import SUPPORTED_SYMBOLS


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = MarketDataSettings.from_env()
    clock = SystemClock()
    provider = build_market_provider(settings)
    cache = PriceCache(SUPPORTED_SYMBOLS, settings.stale_after_ms, clock)
    service = MarketDataService(
        provider,
        cache,
        SUPPORTED_SYMBOLS,
        settings.active_poll_interval_ms,
    )
    app.state.price_cache = cache
    app.state.market_service = service
    app.state.llm_status = "disabled"
    try:
        await service.start()
        yield
    finally:
        await service.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="FinAlly", lifespan=lifespan)
    app.include_router(health_router)
    app.include_router(stream_router)
    return app


app = create_app()
