from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from decimal import Decimal

from .clock import Clock, SystemClock
from .models import CENT, BatchResult, DailyBar, DataRecency, PriceObservation
from .simulation import SIMULATION_TZ, EngineBar, PriceEngine, SimulationConfig
from .symbols import normalize_symbols


def _bar_close_utc(trading_date: date) -> datetime:
    return datetime.combine(
        trading_date, time(16), tzinfo=SIMULATION_TZ
    ).astimezone(UTC)


class SimulatedMarketDataProvider:
    source = "simulator"

    def __init__(
        self, config: SimulationConfig, clock: Clock | None = None
    ) -> None:
        self._clock = clock or SystemClock()
        self._engine = PriceEngine(config, self._clock.now_utc())
        self._lock = asyncio.Lock()

    async def get_latest(
        self, symbols: Sequence[str]
    ) -> BatchResult[PriceObservation]:
        requested = normalize_symbols(symbols)
        received_at = self._clock.now_utc()
        async with self._lock:
            self._engine.step(received_at)
            snapshot = self._engine.snapshot(requested)
        values = {
            item.symbol: PriceObservation(
                item.symbol,
                Decimal(str(item.price)).quantize(CENT),
                item.as_of,
                received_at,
                self.source,
                DataRecency.SIMULATED,
                "simulated_tick",
            )
            for item in snapshot
        }
        return BatchResult(values, frozenset(requested) - values.keys())

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]:
        requested = normalize_symbols(symbols)
        async with self._lock:
            bars = self._engine.daily_bars(requested, trading_date)
        values = {symbol: _to_daily_bar(bar) for symbol, bar in bars.items()}
        return BatchResult(values, frozenset(requested) - values.keys())

    async def aclose(self) -> None:
        return None


def _to_daily_bar(bar: EngineBar) -> DailyBar:
    def quantize(value: float) -> Decimal:
        return Decimal(str(value)).quantize(CENT)

    return DailyBar(
        symbol=bar.symbol,
        trading_date=bar.trading_date,
        open=quantize(bar.open),
        high=quantize(bar.high),
        low=quantize(bar.low),
        close=quantize(bar.close),
        volume=Decimal(str(int(bar.volume))),
        vwap=quantize(bar.vwap),
        as_of=_bar_close_utc(bar.trading_date),
        source="simulator",
        recency=DataRecency.SIMULATED,
        adjusted=True,
    )

