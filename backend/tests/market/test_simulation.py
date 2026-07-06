from __future__ import annotations

import math
from datetime import timedelta

import pytest

from app.market.clock import ManualClock
from app.market.models import DataRecency
from app.market.simulation import (
    DEFAULT_SYMBOL_CONFIGS,
    EventConfig,
    PriceEngine,
    SimulationConfig,
)
from app.market.simulator import SimulatedMarketDataProvider
from app.market.symbols import SUPPORTED_SYMBOLS


def config(seed=42, *, events=0, history_days=5):
    return SimulationConfig(
        DEFAULT_SYMBOL_CONFIGS,
        EventConfig(events_per_second=events),
        seed,
        history_days,
    )


def sequence(start, seed):
    engine = PriceEngine(config(seed), start)
    now = start
    output = []
    for _ in range(100):
        now += timedelta(milliseconds=500)
        engine.step(now)
        output.extend(item.price for item in engine.snapshot(SUPPORTED_SYMBOLS))
    return output


def test_same_seed_produces_exact_same_sequence(start):
    assert sequence(start, 42) == sequence(start, 42)


def test_different_seeds_diverge(start):
    assert sequence(start, 42) != sequence(start, 43)


def test_snapshot_reads_do_not_change_future_path(start):
    first = PriceEngine(config(), start)
    second = PriceEngine(config(), start)
    first.snapshot(SUPPORTED_SYMBOLS)
    first.snapshot(SUPPORTED_SYMBOLS)
    now = start + timedelta(seconds=1)
    first.step(now)
    second.step(now)
    assert first.snapshot(SUPPORTED_SYMBOLS) == second.snapshot(SUPPORTED_SYMBOLS)


def test_prices_remain_finite_and_positive(start):
    engine = PriceEngine(config(), start)
    now = start
    for _ in range(10_000):
        now += timedelta(seconds=5)
        engine.step(now)
    assert all(
        math.isfinite(item.price) and item.price > 0
        for item in engine.snapshot(SUPPORTED_SYMBOLS)
    )


def test_elapsed_time_is_clamped_to_five_seconds(start):
    long_gap = PriceEngine(config(), start)
    five_seconds = PriceEngine(config(), start)
    long_gap.step(start + timedelta(hours=6))
    five_seconds.step(start + timedelta(seconds=5))
    long_prices = [item.price for item in long_gap.snapshot(SUPPORTED_SYMBOLS)]
    short_prices = [
        item.price for item in five_seconds.snapshot(SUPPORTED_SYMBOLS)
    ]
    assert long_prices == short_prices


def test_engine_rejects_backward_time(start):
    engine = PriceEngine(config(), start)
    with pytest.raises(ValueError):
        engine.step(start - timedelta(seconds=1))


def test_synthetic_history_has_valid_ohlc_and_excludes_current_date(start):
    engine = PriceEngine(config(history_days=3), start)
    current = start.astimezone().date()
    assert engine.daily_bars(SUPPORTED_SYMBOLS, current) == {}
    prior = (start - timedelta(days=1)).astimezone().date()
    bars = engine.daily_bars(SUPPORTED_SYMBOLS, prior)
    assert len(bars) == 10
    for bar in bars.values():
        assert bar.low <= min(bar.open, bar.close)
        assert bar.high >= max(bar.open, bar.close)
        assert bar.low <= bar.vwap <= bar.high


@pytest.mark.asyncio
async def test_simulator_provider_contract_and_rounding(start):
    clock = ManualClock(start)
    provider = SimulatedMarketDataProvider(config(), clock)
    clock.advance(0.5)
    result = await provider.get_latest([" aapl ", "AAPL", "MSFT"])
    assert tuple(result.values) == ("AAPL", "MSFT")
    assert result.complete
    for item in result.values.values():
        assert item.price.as_tuple().exponent == -2
        assert item.recency is DataRecency.SIMULATED
        assert item.as_of.utcoffset().total_seconds() == 0


@pytest.mark.asyncio
async def test_simulator_exact_date_miss_is_explicit(start):
    provider = SimulatedMarketDataProvider(config(), ManualClock(start))
    result = await provider.get_daily_bars(
        ["AAPL"], start.astimezone().date()
    )
    assert result.values == {}
    assert result.missing == {"AAPL"}

