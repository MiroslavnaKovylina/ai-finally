from __future__ import annotations

import asyncio

import pytest

from app.market.cache import PriceCache
from app.market.config import MarketDataSettings
from app.market.factory import build_market_provider
from app.market.massive import MassiveMarketDataProvider
from app.market.models import BatchResult
from app.market.provider import (
    MarketDataRateLimitError,
    MarketDataTransientError,
)
from app.market.service import MarketDataService
from app.market.simulator import SimulatedMarketDataProvider

from conftest import batch, observation


class StubProvider:
    source = "stub"

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.closed = 0
        self.calls = 0

    async def get_latest(self, symbols):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def get_daily_bars(self, symbols, trading_date):
        return BatchResult({}, frozenset(symbols))

    async def aclose(self):
        self.closed += 1


@pytest.mark.asyncio
async def test_start_populates_cache_and_stop_is_idempotent(clock):
    provider = StubProvider([batch(observation("AAPL", "10.00", clock.now_utc()))])
    cache = PriceCache(["AAPL"], 1000, clock)
    service = MarketDataService(provider, cache, ["AAPL"], 60_000)
    await service.start()
    assert cache.get("AAPL") is not None
    assert service.running
    await service.stop()
    await service.stop()
    assert provider.closed == 1
    assert not service.running


@pytest.mark.asyncio
async def test_failures_leave_cache_untouched_and_success_resets(clock):
    provider = StubProvider(
        [
            MarketDataTransientError("offline"),
            batch(observation("AAPL", "10.00", clock.now_utc())),
        ]
    )
    cache = PriceCache(["AAPL"], 1000, clock)
    service = MarketDataService(
        provider, cache, ["AAPL"], 1000, jitter=lambda low, high: 0
    )
    await service._poll_once()
    assert cache.get("AAPL") is None
    assert service.last_error == "offline"
    assert service._next_delay() == 2
    await service._poll_once()
    assert cache.get("AAPL") is not None
    assert service.last_error is None
    assert service._next_delay() == 1


def test_backoff_is_exponential_capped_and_retry_after_dominates(clock):
    provider = StubProvider([])
    cache = PriceCache(["AAPL"], 1000, clock)
    service = MarketDataService(
        provider, cache, ["AAPL"], 1000, jitter=lambda low, high: 0
    )
    for expected in (2, 4, 8, 16, 32, 60, 60):
        service._note_failure("failure")
        assert service._next_delay() == expected
    service._note_failure("limited", retry_after=120)
    assert service._next_delay() == 120


@pytest.mark.asyncio
async def test_rate_limit_hint_is_recorded(clock):
    provider = StubProvider([MarketDataRateLimitError("limited", 30)])
    cache = PriceCache(["AAPL"], 1000, clock)
    service = MarketDataService(
        provider, cache, ["AAPL"], 1000, jitter=lambda low, high: 0
    )
    await service._poll_once()
    assert service._next_delay() == 30


@pytest.mark.asyncio
async def test_retry_after_is_a_hard_floor_despite_negative_jitter(clock):
    provider = StubProvider([MarketDataRateLimitError("limited", 30)])
    cache = PriceCache(["AAPL"], 1000, clock)
    service = MarketDataService(
        provider, cache, ["AAPL"], 1000, jitter=lambda low, high: low
    )
    await service._poll_once()
    assert service._next_delay() == 30


@pytest.mark.asyncio
async def test_concurrent_start_is_idempotent(clock):
    provider = StubProvider([batch(observation("AAPL", "10.00", clock.now_utc()))])
    service = MarketDataService(
        provider, PriceCache(["AAPL"], 1000, clock), ["AAPL"], 60_000
    )
    await asyncio.gather(service.start(), service.start())
    assert provider.calls == 1
    await service.stop()


@pytest.mark.asyncio
async def test_poll_loop_never_overlaps_slow_provider(clock):
    class SlowProvider:
        source = "slow"

        def __init__(self):
            self.in_flight = 0
            self.max_in_flight = 0
            self.closed = 0

        async def get_latest(self, symbols):
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            await asyncio.sleep(0.015)
            self.in_flight -= 1
            return batch(observation("AAPL", "10.00", clock.now_utc()))

        async def get_daily_bars(self, symbols, trading_date):
            raise NotImplementedError

        async def aclose(self):
            self.closed += 1

    provider = SlowProvider()
    service = MarketDataService(
        provider, PriceCache(["AAPL"], 1000, clock), ["AAPL"], 1
    )
    await service.start()
    await asyncio.sleep(0.05)
    await service.stop()
    assert provider.max_in_flight == 1


@pytest.mark.asyncio
async def test_factory_selects_provider_from_trimmed_key():
    simulator = build_market_provider(
        MarketDataSettings(massive_api_key=" ", simulator_seed=42)
    )
    massive = build_market_provider(MarketDataSettings(massive_api_key="key"))
    assert isinstance(simulator, SimulatedMarketDataProvider)
    assert isinstance(massive, MassiveMarketDataProvider)
    await simulator.aclose()
    await massive.aclose()
