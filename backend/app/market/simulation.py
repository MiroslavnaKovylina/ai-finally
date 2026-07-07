from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from types import MappingProxyType
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 60 * 60
TRADING_SECONDS_PER_DAY = 6.5 * 60 * 60
MAX_ELAPSED_SECONDS = 5.0
EMERGENCY_PRICE_FLOOR = 1e-6
SIMULATION_TZ = ZoneInfo("America/New_York")


def _require_aware_utc(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
        raise ValueError("timestamp must be an aware UTC datetime")


@dataclass(frozen=True, slots=True)
class SymbolConfig:
    seed_price: float
    drift: float
    volatility: float
    sector: str
    market_loading: float = 0.45
    sector_loading: float = 0.45
    base_daily_volume: float = 40_000_000.0

    def __post_init__(self) -> None:
        numeric = (
            self.seed_price,
            self.drift,
            self.volatility,
            self.market_loading,
            self.sector_loading,
            self.base_daily_volume,
        )
        if not all(math.isfinite(value) for value in numeric):
            raise ValueError("symbol configuration values must be finite")
        if not self.sector:
            raise ValueError("sector must be non-empty")
        if self.market_loading**2 + self.sector_loading**2 > 1:
            raise ValueError("market_loading² + sector_loading² must be <= 1")
        if self.seed_price <= 0 or self.volatility < 0:
            raise ValueError("seed price must be positive, volatility >= 0")
        if self.base_daily_volume <= 0:
            raise ValueError("base daily volume must be positive")


@dataclass(frozen=True, slots=True)
class EventConfig:
    events_per_second: float = 1 / 180
    min_jump: float = 0.02
    max_jump: float = 0.05
    cooldown_seconds: float = 120

    def __post_init__(self) -> None:
        if not all(
            math.isfinite(value)
            for value in (
                self.events_per_second,
                self.min_jump,
                self.max_jump,
                self.cooldown_seconds,
            )
        ):
            raise ValueError("event configuration values must be finite")
        if (
            self.events_per_second < 0
            or self.min_jump < 0
            or self.max_jump < self.min_jump
            or self.cooldown_seconds < 0
        ):
            raise ValueError("invalid event configuration")


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    symbols: Mapping[str, SymbolConfig]
    events: EventConfig
    seed: int
    history_days: int = 30

    def __post_init__(self) -> None:
        if not self.symbols:
            raise ValueError("at least one symbol is required")
        if self.history_days < 0:
            raise ValueError("history_days cannot be negative")
        if any(not symbol for symbol in self.symbols):
            raise ValueError("symbols must be non-empty")
        object.__setattr__(self, "symbols", MappingProxyType(dict(self.symbols)))


DEFAULT_SYMBOL_CONFIGS: Mapping[str, SymbolConfig] = {
    "AAPL": SymbolConfig(190, 0.08, 0.28, "technology"),
    "GOOGL": SymbolConfig(175, 0.08, 0.30, "technology"),
    "MSFT": SymbolConfig(420, 0.08, 0.25, "technology"),
    "AMZN": SymbolConfig(185, 0.09, 0.32, "consumer-tech"),
    "TSLA": SymbolConfig(250, 0.10, 0.55, "automotive"),
    "NVDA": SymbolConfig(135, 0.10, 0.50, "semiconductors"),
    "META": SymbolConfig(500, 0.09, 0.35, "technology"),
    "JPM": SymbolConfig(200, 0.06, 0.22, "financials"),
    "V": SymbolConfig(275, 0.07, 0.20, "financials"),
    "NFLX": SymbolConfig(650, 0.09, 0.40, "media"),
}


@dataclass(frozen=True, slots=True)
class EnginePrice:
    symbol: str
    price: float
    as_of: datetime


@dataclass(frozen=True, slots=True)
class EngineBar:
    symbol: str
    trading_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    vwap: float


@dataclass(slots=True)
class _BarAccumulator:
    trading_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True, slots=True)
class _ActiveEvent:
    symbol: str
    log_jump: float


def _trading_date(now: datetime) -> date:
    return now.astimezone(SIMULATION_TZ).date()


def _derive_history_seed(seed: int, symbol: str) -> int:
    digest = hashlib.sha256(f"{seed}:history:{symbol}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


class _SyntheticHistory:
    def __init__(self, config: SimulationConfig) -> None:
        self._config = config

    def generate(self, end_before: date) -> dict[str, dict[date, EngineBar]]:
        output: dict[str, dict[date, EngineBar]] = {}
        daily_dt = 1 / 252
        for symbol in sorted(self._config.symbols):
            cfg = self._config.symbols[symbol]
            rng = random.Random(_derive_history_seed(self._config.seed, symbol))
            bars: dict[date, EngineBar] = {}
            close = float(cfg.seed_price)
            day = end_before
            for _ in range(self._config.history_days):
                day -= timedelta(days=1)
                log_return = (
                    cfg.drift - 0.5 * cfg.volatility**2
                ) * daily_dt + cfg.volatility * math.sqrt(daily_dt) * rng.gauss(0, 1)
                open_ = close / math.exp(log_return)
                spread = abs(rng.gauss(0, 0.5)) * cfg.volatility * math.sqrt(daily_dt)
                high = max(open_, close) * (1 + spread)
                low = min(open_, close) * max(1 - spread, 0.01)
                volume = cfg.base_daily_volume * math.exp(rng.gauss(0, 0.3))
                vwap = min(max((open_ + high + low + close) / 4, low), high)
                bars[day] = EngineBar(
                    symbol,
                    day,
                    open_,
                    high,
                    low,
                    close,
                    max(1, round(volume)),
                    vwap,
                )
                close = open_
            output[symbol] = bars
        return output


class PriceEngine:
    def __init__(self, config: SimulationConfig, start_time: datetime) -> None:
        _require_aware_utc(start_time)
        self._config = config
        self._rng = random.Random(config.seed)
        self._symbols = tuple(sorted(config.symbols))
        self._sectors = tuple(sorted({item.sector for item in config.symbols.values()}))
        self._prices = {
            symbol: float(config.symbols[symbol].seed_price) for symbol in self._symbols
        }
        self._as_of = start_time
        self._last_step = start_time
        self._cooldowns = dict.fromkeys(self._symbols, 0.0)
        start_date = _trading_date(start_time)
        self._archived = _SyntheticHistory(config).generate(start_date)
        self._bars = {
            symbol: _BarAccumulator(start_date, price, price, price, price, 0)
            for symbol, price in self._prices.items()
        }

    def step(self, now: datetime) -> None:
        _require_aware_utc(now)
        raw_elapsed = (now - self._last_step).total_seconds()
        if raw_elapsed < 0:
            raise ValueError("engine time cannot move backward")
        elapsed = min(raw_elapsed, MAX_ELAPSED_SECONDS)
        if raw_elapsed > 0:
            self._last_step = now
        if elapsed == 0:
            return
        dt = elapsed / TRADING_SECONDS_PER_YEAR
        market_z = self._rng.gauss(0, 1)
        sector_z = {name: self._rng.gauss(0, 1) for name in self._sectors}
        event = self._maybe_event(elapsed)
        next_prices: dict[str, float] = {}
        tick_volumes: dict[str, float] = {}
        for symbol in self._symbols:
            cfg = self._config.symbols[symbol]
            residual = math.sqrt(1 - cfg.market_loading**2 - cfg.sector_loading**2)
            correlated_z = (
                cfg.market_loading * market_z
                + cfg.sector_loading * sector_z[cfg.sector]
                + residual * self._rng.gauss(0, 1)
            )
            jump = event.log_jump if event and event.symbol == symbol else 0
            log_return = (
                (cfg.drift - 0.5 * cfg.volatility**2) * dt
                + cfg.volatility * math.sqrt(dt) * correlated_z
                + jump
            )
            next_prices[symbol] = max(
                self._prices[symbol] * math.exp(log_return),
                EMERGENCY_PRICE_FLOOR,
            )
            tick_volumes[symbol] = self._tick_volume(symbol, elapsed)
        self._validate(next_prices)
        self._commit(next_prices, tick_volumes, now, elapsed, event)

    def _maybe_event(self, elapsed: float) -> _ActiveEvent | None:
        cfg = self._config.events
        probability = 1 - math.exp(-cfg.events_per_second * elapsed)
        if self._rng.random() >= probability:
            return None
        eligible = [symbol for symbol in self._symbols if self._cooldowns[symbol] <= 0]
        if not eligible:
            return None
        symbol = self._rng.choice(eligible)
        magnitude = self._rng.uniform(cfg.min_jump, cfg.max_jump)
        sign = 1 if self._rng.random() < 0.5 else -1
        return _ActiveEvent(symbol, sign * magnitude)

    def _commit(
        self,
        prices: dict[str, float],
        tick_volumes: dict[str, float],
        now: datetime,
        elapsed: float,
        event: _ActiveEvent | None,
    ) -> None:
        self._prices = prices
        self._as_of = now
        for symbol in self._symbols:
            self._cooldowns[symbol] = max(0, self._cooldowns[symbol] - elapsed)
        if event:
            self._cooldowns[event.symbol] = self._config.events.cooldown_seconds
        today = _trading_date(now)
        for symbol in self._symbols:
            bar = self._bars[symbol]
            if bar.trading_date != today:
                self._archive(symbol, bar)
                bar = _BarAccumulator(
                    today, bar.close, bar.close, bar.close, bar.close, 0
                )
                self._bars[symbol] = bar
            price = prices[symbol]
            bar.high = max(bar.high, price)
            bar.low = min(bar.low, price)
            bar.close = price
            bar.volume += tick_volumes[symbol]

    def _tick_volume(self, symbol: str, elapsed: float) -> float:
        cfg = self._config.symbols[symbol]
        noise = math.exp(self._rng.gauss(0, 0.3))
        return cfg.base_daily_volume * elapsed / TRADING_SECONDS_PER_DAY * noise

    def _archive(self, symbol: str, bar: _BarAccumulator) -> None:
        vwap = min(
            max((bar.open + bar.high + bar.low + bar.close) / 4, bar.low),
            bar.high,
        )
        self._archived.setdefault(symbol, {})[bar.trading_date] = EngineBar(
            symbol,
            bar.trading_date,
            bar.open,
            bar.high,
            bar.low,
            bar.close,
            max(1, round(bar.volume)),
            vwap,
        )

    def _validate(self, prices: dict[str, float]) -> None:
        if set(prices) != set(self._symbols):
            raise AssertionError("engine must produce every configured symbol")
        if any(not math.isfinite(price) or price <= 0 for price in prices.values()):
            raise AssertionError("simulated prices must be finite and positive")

    def snapshot(self, symbols: Sequence[str]) -> tuple[EnginePrice, ...]:
        return tuple(
            EnginePrice(symbol, self._prices[symbol], self._as_of)
            for symbol in symbols
            if symbol in self._prices
        )

    def daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> dict[str, EngineBar]:
        return {
            symbol: bar
            for symbol in symbols
            if (bar := self._archived.get(symbol, {}).get(trading_date)) is not None
        }
