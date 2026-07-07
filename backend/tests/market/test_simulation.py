from __future__ import annotations

import math
import statistics
from datetime import timedelta

import pytest

from app.market.clock import ManualClock
from app.market.models import DataRecency
from app.market.simulation import (
    DEFAULT_SYMBOL_CONFIGS,
    EventConfig,
    PriceEngine,
    SimulationConfig,
    SymbolConfig,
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
    short_prices = [item.price for item in five_seconds.snapshot(SUPPORTED_SYMBOLS)]
    assert long_prices == short_prices


def test_engine_rejects_backward_time(start):
    engine = PriceEngine(config(), start)
    with pytest.raises(ValueError):
        engine.step(start - timedelta(seconds=1))


@pytest.mark.parametrize(
    ("drift", "volatility"),
    [
        (math.nan, 0.2),
        (0.1, math.inf),
    ],
)
def test_symbol_configuration_rejects_non_finite_values(drift, volatility):
    with pytest.raises(ValueError):
        SymbolConfig(100, drift, volatility, "test")


def test_event_configuration_rejects_non_finite_values():
    with pytest.raises(ValueError):
        EventConfig(events_per_second=math.nan)


def test_event_jump_respects_magnitude_and_cooldown(start):
    cfg = SimulationConfig(
        {"AAPL": SymbolConfig(100, 0, 0, "test")},
        EventConfig(
            events_per_second=1e9,
            min_jump=0.03,
            max_jump=0.03,
            cooldown_seconds=10,
        ),
        seed=3,
        history_days=0,
    )
    engine = PriceEngine(cfg, start)
    engine.step(start + timedelta(seconds=1))
    first = engine.snapshot(["AAPL"])[0].price
    assert abs(math.log(first / 100)) == pytest.approx(0.03)
    engine.step(start + timedelta(seconds=2))
    assert engine.snapshot(["AAPL"])[0].price == first


def test_history_generation_does_not_change_live_path(start):
    with_history = PriceEngine(config(history_days=30), start)
    without_history = PriceEngine(config(history_days=0), start)
    now = start
    for _ in range(20):
        now += timedelta(milliseconds=500)
        with_history.step(now)
        without_history.step(now)
    assert with_history.snapshot(SUPPORTED_SYMBOLS) == without_history.snapshot(
        SUPPORTED_SYMBOLS
    )


def test_market_and_sector_correlations_are_positive(start):
    engine = PriceEngine(config(seed=123), start)
    returns = {symbol: [] for symbol in SUPPORTED_SYMBOLS}
    previous = {item.symbol: item.price for item in engine.snapshot(SUPPORTED_SYMBOLS)}
    now = start
    for _ in range(5000):
        now += timedelta(seconds=5)
        engine.step(now)
        for item in engine.snapshot(SUPPORTED_SYMBOLS):
            returns[item.symbol].append(math.log(item.price / previous[item.symbol]))
            previous[item.symbol] = item.price
    same_sector = statistics.correlation(returns["AAPL"], returns["MSFT"])
    cross_sector = statistics.correlation(returns["AAPL"], returns["TSLA"])
    assert cross_sector > 0
    assert same_sector > cross_sector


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


def test_date_rollover_archives_completed_live_bar(start):
    engine = PriceEngine(config(history_days=0), start)
    next_day = start + timedelta(days=1)
    engine.step(next_day)
    completed_date = start.astimezone().date()
    bars = engine.daily_bars(["AAPL"], completed_date)
    assert bars["AAPL"].trading_date == completed_date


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
    result = await provider.get_daily_bars(["AAPL"], start.astimezone().date())
    assert result.values == {}
    assert result.missing == {"AAPL"}
