from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from typing import cast

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.chat import router as chat_router
from .api.health import router as health_router
from .api.portfolio import router as portfolio_router
from .api.stream import router as stream_router
from .api.watchlist import router as watchlist_router
from .db import SnapshotTask, init_db
from .errors import install_error_handlers
from .llm import llm_status
from .market.cache import PriceCache
from .market.clock import SystemClock
from .market.config import MarketDataSettings
from .market.factory import build_market_provider
from .market.service import MarketDataService
from .market.symbols import SUPPORTED_SYMBOLS
from .services import AppState, total_portfolio_value

DEFAULT_DB_PATH = str(Path("db") / "finally.db")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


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
    app.state.llm_status = llm_status()

    db_path = os.environ.get("DB_PATH", DEFAULT_DB_PATH)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    db = await init_db(db_path)
    app.state.db = db

    state = cast(AppState, app.state)

    async def value_provider() -> Decimal:
        return await total_portfolio_value(state)

    snapshot_task = SnapshotTask(db, value_provider)
    app.state.snapshot_task = snapshot_task

    try:
        await service.start()
        if not db.just_seeded:
            await snapshot_task.record_once()
        await snapshot_task.start()
        yield
    finally:
        await snapshot_task.stop()
        await service.stop()
        await db.close()


def create_app() -> FastAPI:
    app = FastAPI(title="FinAlly", lifespan=lifespan)
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(stream_router)
    app.include_router(portfolio_router)
    app.include_router(watchlist_router)
    app.include_router(chat_router)
    if STATIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
