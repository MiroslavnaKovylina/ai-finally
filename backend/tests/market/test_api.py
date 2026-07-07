from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import app.main as main_module

from app.api.health import router as health_router
from app.api.stream import _merge_latest, price_event_stream
from app.market.cache import PriceCache
from app.market.symbols import SUPPORTED_SYMBOLS

from conftest import batch, observation


def populate(cache, clock):
    cache.apply(
        batch(
            *[
                observation(symbol, f"{index + 1}.00", clock.now_utc())
                for index, symbol in enumerate(SUPPORTED_SYMBOLS)
            ]
        )
    )


@pytest.mark.asyncio
async def test_event_stream_snapshot_update_and_disconnect_cleanup(clock):
    cache = PriceCache(SUPPORTED_SYMBOLS, 1000, clock)
    populate(cache, clock)
    stream = price_event_stream(cache, heartbeat_seconds=1)
    snapshot = await anext(stream)
    assert snapshot.startswith("event: snapshot\n")
    payload = json.loads(snapshot.split("data: ", 1)[1])
    assert len(payload["prices"]) == 10
    assert cache.subscriber_count == 1
    clock.advance(0.1)
    cache.apply(batch(observation("AAPL", "99.00", clock.now_utc())))
    update = await anext(stream)
    update_payload = json.loads(update.split("data: ", 1)[1])
    assert [item["ticker"] for item in update_payload["prices"]] == ["AAPL"]
    await stream.aclose()
    assert cache.subscriber_count == 0


@pytest.mark.asyncio
async def test_event_stream_heartbeat(clock):
    cache = PriceCache(["AAPL"], 1000, clock)
    stream = price_event_stream(cache, heartbeat_seconds=0.001)
    await anext(stream)
    assert await anext(stream) == ": heartbeat\n\n"
    await stream.aclose()


@pytest.mark.asyncio
async def test_event_stream_rejects_invalid_heartbeat(clock):
    stream = price_event_stream(PriceCache(["AAPL"], 1000, clock), heartbeat_seconds=0)
    with pytest.raises(ValueError):
        await anext(stream)


@pytest.mark.asyncio
async def test_lifespan_closes_provider_when_initial_cache_apply_fails(
    clock, monkeypatch
):
    class BrokenProvider:
        source = "broken"

        def __init__(self):
            self.closed = 0

        async def get_latest(self, symbols):
            return batch(observation("IBM", "10.00", clock.now_utc()))

        async def get_daily_bars(self, symbols, trading_date):
            raise NotImplementedError

        async def aclose(self):
            self.closed += 1

    provider = BrokenProvider()
    monkeypatch.setattr(main_module, "build_market_provider", lambda settings: provider)
    with pytest.raises(ValueError, match="does not support"):
        async with main_module.lifespan(FastAPI()):
            pass
    assert provider.closed == 1


def test_merge_latest_coalesces_by_symbol(clock):
    cache = PriceCache(["AAPL", "MSFT"], 1000, clock)
    first = cache.apply(batch(observation("AAPL", "10.00", clock.now_utc())))
    clock.advance(0.1)
    newer_aapl = cache.apply(batch(observation("AAPL", "11.00", clock.now_utc())))
    msft = cache.apply(batch(observation("MSFT", "20.00", clock.now_utc())))
    merged = _merge_latest(first, newer_aapl + msft)
    assert [(item.symbol, float(item.price)) for item in merged] == [
        ("AAPL", 11.0),
        ("MSFT", 20.0),
    ]


@pytest.mark.asyncio
async def test_health_reports_market_readiness(clock):
    cache = PriceCache(SUPPORTED_SYMBOLS, 1000, clock)
    app = FastAPI()
    app.state.price_cache = cache
    app.state.llm_status = "mock"
    app.include_router(health_router)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/health")
        assert response.json()["market_data"] == "starting"
        populate(cache, clock)
        response = await client.get("/api/health")
        assert response.json() == {
            "status": "ok",
            "market_data": "ready",
            "llm": "mock",
        }
