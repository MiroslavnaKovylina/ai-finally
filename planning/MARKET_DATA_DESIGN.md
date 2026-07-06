# Market data backend — detailed design

This document is the implementation-level design for the FinAlly market data
subsystem. It turns the contracts in [MARKET_INTERFACE.md](MARKET_INTERFACE.md),
[MARKET_SIMULATOR.md](MARKET_SIMULATOR.md), and [MASSIVE_API.md](MASSIVE_API.md)
into concrete modules, code, and tests. Where those documents state a rule,
this document shows how the code enforces it. On any conflict, the three
contract documents win; file an update rather than diverging silently.

Scope: everything under `backend/app/market/` plus the SSE endpoint
(`GET /api/stream/prices`), the market-data portion of `GET /api/health`, and
FastAPI lifespan wiring. Out of scope: portfolio/trade execution (it consumes
`PriceCache` but is designed elsewhere), the LLM integration, and the frontend.

## 1. Package layout

```text
backend/app/market/
├── __init__.py        # re-exports the public surface
├── symbols.py         # supported-symbol constants and normalization
├── models.py          # source-neutral immutable value objects
├── provider.py        # MarketDataProvider protocol + exception hierarchy
├── clock.py           # Clock protocol + SystemClock (injectable time)
├── simulation.py      # pure price engine, events, daily bars, history
├── simulator.py       # SimulatedMarketDataProvider (async adapter + lock)
├── massive.py         # MassiveMarketDataProvider (httpx adapter + parsing)
├── factory.py         # environment-driven provider selection
├── cache.py           # PriceCache: latest/previous price, freshness, pub/sub
└── service.py         # MarketDataService: polling loop, backoff, lifecycle
```

Import rules (enforced by a lint/test, see §12):

- `simulation.py` imports nothing from asyncio, httpx, or FastAPI. It is pure
  and synchronous.
- Routes, SSE code, trade execution, and `service.py` import only
  `provider.py`, `models.py`, `cache.py`, and `factory.py` — never
  `massive.py` or `simulator.py` directly.
- Only `factory.py` imports both concrete providers.

## 2. Configuration

Market data reads a typed settings object built once at startup from the
environment (the project-wide `Settings` can embed this or flatten it — the
fields and defaults are what matter):

```python
# backend/app/market/config.py (or fields on the app-wide Settings)
from __future__ import annotations

from dataclasses import dataclass

from .models import DataRecency


@dataclass(frozen=True, slots=True)
class MarketDataSettings:
    massive_api_key: str | None = None          # MASSIVE_API_KEY
    massive_poll_interval_ms: int = 15_000      # MASSIVE_POLL_INTERVAL_MS
    market_data_interval_ms: int = 500          # MARKET_DATA_INTERVAL_MS
    market_data_timeout_ms: int = 5_000         # MARKET_DATA_TIMEOUT_MS
    price_stale_after_ms: int | None = None     # PRICE_STALE_AFTER_MS
    massive_data_recency: DataRecency = DataRecency.UNKNOWN  # MASSIVE_DATA_RECENCY
    simulator_seed: int | None = None           # SIMULATOR_SEED (tests/debug)
    simulator_history_days: int = 30            # SIMULATOR_HISTORY_DAYS

    @property
    def uses_massive(self) -> bool:
        return bool((self.massive_api_key or "").strip())

    @property
    def active_poll_interval_ms(self) -> int:
        return (
            self.massive_poll_interval_ms
            if self.uses_massive
            else self.market_data_interval_ms
        )

    @property
    def stale_after_ms(self) -> int:
        if self.price_stale_after_ms is not None:
            return self.price_stale_after_ms
        return 2 * self.active_poll_interval_ms
```

Validation at startup (fail fast with a clear message, never log the key):

- all intervals and timeouts must be positive integers;
- if `price_stale_after_ms` is set explicitly, it must exceed
  `active_poll_interval_ms` (PLAN.md §5) — otherwise refuse to start;
- `massive_data_recency` must parse into `real_time`, `delayed`, or `unknown`
  and defaults to `unknown` — a key alone never implies real-time data;
- `simulator_seed` defaults to `None`, meaning production runs draw one seed
  from `random.SystemRandom` at startup and log it (so a run can be replayed);
  tests always pass a fixed seed.

## 3. Supported symbols and normalization

Exactly ten symbols are supported everywhere (PLAN.md §8). Normalization is
one shared function so providers, routes, and trade execution cannot drift:

```python
# backend/app/market/symbols.py
from __future__ import annotations

from typing import Sequence

SUPPORTED_SYMBOLS: tuple[str, ...] = (
    "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
    "NVDA", "META", "JPM", "V", "NFLX",
)
_SUPPORTED_SET = frozenset(SUPPORTED_SYMBOLS)


class UnsupportedSymbolError(ValueError):
    """Raised before any provider I/O for symbols outside the supported ten."""

    def __init__(self, symbol: str) -> None:
        super().__init__(f"unsupported symbol: {symbol!r}")
        self.symbol = symbol


def normalize_symbols(symbols: Sequence[str]) -> tuple[str, ...]:
    """Trim, uppercase, de-duplicate preserving order, reject unsupported.

    Raises ValueError for an empty request or blank entries and
    UnsupportedSymbolError for anything outside SUPPORTED_SYMBOLS.
    Runs before provider I/O in every implementation.
    """
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in symbols:
        symbol = raw.strip().upper()
        if not symbol:
            raise ValueError("symbols must be non-empty strings")
        if symbol not in _SUPPORTED_SET:
            raise UnsupportedSymbolError(symbol)
        if symbol not in seen:
            seen.add(symbol)
            normalized.append(symbol)
    if not normalized:
        raise ValueError("at least one symbol is required")
    return tuple(normalized)
```

The API layer maps `UnsupportedSymbolError` to the `UNSUPPORTED_SYMBOL`
error envelope (`422`); it never reaches a provider.

## 4. Models and protocol (`models.py`, `provider.py`)

These are the types from MARKET_INTERFACE.md, verbatim in behavior. All
present datetimes are timezone-aware UTC. All prices are `Decimal`, converted
at the provider boundary with `Decimal(str(value))` and quantized to cents.

```python
# backend/app/market/models.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Generic, Mapping, TypeVar

CENT = Decimal("0.01")


class DataRecency(StrEnum):
    REAL_TIME = "real_time"
    DELAYED = "delayed"
    END_OF_DAY = "end_of_day"
    SIMULATED = "simulated"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class PriceObservation:
    symbol: str
    price: Decimal
    as_of: datetime | None       # vendor observation time; None if unknown
    received_at: datetime        # local receipt time (freshness basis)
    source: str                  # "simulator" | "massive"
    recency: DataRecency
    vendor_kind: str             # last_trade, minute_close, day_close,
                                 # previous_close, simulated_tick


@dataclass(frozen=True, slots=True)
class DailyBar:
    symbol: str
    trading_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None
    vwap: Decimal | None
    as_of: datetime
    source: str
    recency: DataRecency
    adjusted: bool


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class BatchResult(Generic[T]):
    values: Mapping[str, T]
    missing: frozenset[str]

    def __post_init__(self) -> None:
        if self.missing.intersection(self.values):
            raise ValueError("a symbol cannot be both present and missing")

    @property
    def complete(self) -> bool:
        return not self.missing
```

```python
# backend/app/market/provider.py
from __future__ import annotations

from datetime import date
from typing import Protocol, Sequence

from .models import BatchResult, DailyBar, PriceObservation


class MarketDataError(Exception):
    """Base exception safe for service-layer handling."""


class MarketDataAuthenticationError(MarketDataError):
    pass


class MarketDataEntitlementError(MarketDataError):
    pass


class MarketDataRateLimitError(MarketDataError):
    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class MarketDataTransientError(MarketDataError):
    pass


class MarketDataProtocolError(MarketDataError):
    pass


class MarketDataProvider(Protocol):
    source: str

    async def get_latest(
        self, symbols: Sequence[str]
    ) -> BatchResult[PriceObservation]: ...

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]: ...

    async def aclose(self) -> None: ...
```

Exception messages never contain the API key, the `Authorization` header, or a
full authenticated URL. The Massive adapter builds messages exclusively from
the status code, a short label, and (when safe) the vendor `status` field.

## 5. Injectable clock

`datetime.now()` appears in exactly one production class; everything else
receives a `Clock`. This is what makes freshness, staleness, and the simulator
path deterministic in tests.

```python
# backend/app/market/clock.py
from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now_utc(self) -> datetime: ...


class SystemClock:
    def now_utc(self) -> datetime:
        return datetime.now(UTC)


class ManualClock:
    """Test clock advanced explicitly."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("ManualClock requires an aware UTC datetime")
        self._now = start

    def now_utc(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> datetime:
        from datetime import timedelta

        self._now += timedelta(seconds=seconds)
        return self._now
```

## 6. Simulator engine (`simulation.py`)

Pure, synchronous, deterministic. No asyncio, no module-level `random`, no
`datetime.now()`. The engine holds full-precision `float` prices; rounding to
`Decimal` cents happens only in the adapter (§7).

### 6.1 Configuration

```python
# backend/app/market/simulation.py
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Mapping, Sequence
from zoneinfo import ZoneInfo

TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 60 * 60  # 5_896_800
TRADING_SECONDS_PER_DAY = 6.5 * 60 * 60
MAX_ELAPSED_SECONDS = 5.0        # wake-from-sleep clamp
EMERGENCY_PRICE_FLOOR = 1e-6     # protects against float underflow only
SIMULATION_TZ = ZoneInfo("America/New_York")


@dataclass(frozen=True, slots=True)
class SymbolConfig:
    seed_price: float
    drift: float                 # annualized
    volatility: float            # annualized
    sector: str
    market_loading: float = 0.45
    sector_loading: float = 0.45
    base_daily_volume: float = 40_000_000.0

    def __post_init__(self) -> None:
        if self.market_loading ** 2 + self.sector_loading ** 2 > 1.0:
            raise ValueError("market_loading² + sector_loading² must be <= 1")
        if self.seed_price <= 0 or self.volatility < 0:
            raise ValueError("seed price must be positive, volatility >= 0")


@dataclass(frozen=True, slots=True)
class EventConfig:
    events_per_second: float = 1.0 / 180.0   # ~one jump every 3 minutes
    min_jump: float = 0.02                    # log-return magnitude
    max_jump: float = 0.05
    cooldown_seconds: float = 120.0


@dataclass(frozen=True, slots=True)
class SimulationConfig:
    symbols: Mapping[str, SymbolConfig]
    events: EventConfig
    seed: int
    history_days: int = 30


DEFAULT_SYMBOL_CONFIGS: Mapping[str, SymbolConfig] = {
    "AAPL":  SymbolConfig(190.0, 0.08, 0.28, "technology"),
    "GOOGL": SymbolConfig(175.0, 0.08, 0.30, "technology"),
    "MSFT":  SymbolConfig(420.0, 0.08, 0.25, "technology"),
    "AMZN":  SymbolConfig(185.0, 0.09, 0.32, "consumer-tech"),
    "TSLA":  SymbolConfig(250.0, 0.10, 0.55, "automotive"),
    "NVDA":  SymbolConfig(135.0, 0.10, 0.50, "semiconductors"),
    "META":  SymbolConfig(500.0, 0.09, 0.35, "technology"),
    "JPM":   SymbolConfig(200.0, 0.06, 0.22, "financials"),
    "V":     SymbolConfig(275.0, 0.07, 0.20, "financials"),
    "NFLX":  SymbolConfig(650.0, 0.09, 0.40, "media"),
}
```

These are the anchors from MARKET_SIMULATOR.md — stable demo values, not
claims about current market prices. Tuning happens here, never in formulas.

### 6.2 Engine state and outputs

```python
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
    """Simulation date in America/New_York (24/7; not an exchange calendar)."""
    return now.astimezone(SIMULATION_TZ).date()


def _derive_history_seed(seed: int, symbol: str) -> int:
    digest = hashlib.sha256(f"{seed}:history:{symbol}".encode()).digest()
    return int.from_bytes(digest[:8], "big")
```

### 6.3 The step function

One `step(now)` per polling cycle. Deterministic RNG draw order per step:

1. one market factor `Z_market`;
2. one factor per sector, iterated in **sorted sector-name order**;
3. event draws: one uniform for occurrence; if an event fires, one `choice`
   over eligible symbols (sorted), one uniform magnitude, one sign draw;
4. per symbol, in **sorted symbol order**: one idiosyncratic gaussian, then
   one volume-noise gaussian.

Snapshots and bar reads consume **zero** draws.

```python
class PriceEngine:
    def __init__(self, config: SimulationConfig, start_time: datetime) -> None:
        _require_aware_utc(start_time)
        self._config = config
        self._rng = random.Random(config.seed)
        self._symbols = tuple(sorted(config.symbols))
        self._sectors = tuple(sorted({c.sector for c in config.symbols.values()}))
        self._prices = {s: float(config.symbols[s].seed_price) for s in self._symbols}
        self._as_of = start_time
        self._last_step = start_time
        self._cooldowns = dict.fromkeys(self._symbols, 0.0)

        start_date = _trading_date(start_time)
        self._archived: dict[str, dict[date, EngineBar]] = _SyntheticHistory(
            config
        ).generate(end_before=start_date)
        self._bars = {
            s: _BarAccumulator(start_date, p, p, p, p, 0.0)
            for s, p in self._prices.items()
        }

    def step(self, now: datetime) -> None:
        _require_aware_utc(now)
        raw_elapsed = (now - self._last_step).total_seconds()
        elapsed = min(max(raw_elapsed, 0.0), MAX_ELAPSED_SECONDS)
        if raw_elapsed > 0.0:
            self._last_step = now          # timestamps never move backward
        if elapsed == 0.0:
            return

        dt = elapsed / TRADING_SECONDS_PER_YEAR
        market_z = self._rng.gauss(0.0, 1.0)
        sector_z = {name: self._rng.gauss(0.0, 1.0) for name in self._sectors}
        event = self._maybe_event(elapsed)

        next_prices: dict[str, float] = {}
        for symbol in self._symbols:
            cfg = self._config.symbols[symbol]
            idio_z = self._rng.gauss(0.0, 1.0)
            residual = math.sqrt(
                1.0 - cfg.market_loading ** 2 - cfg.sector_loading ** 2
            )
            correlated_z = (
                cfg.market_loading * market_z
                + cfg.sector_loading * sector_z[cfg.sector]
                + residual * idio_z
            )
            jump = event.log_jump if event and event.symbol == symbol else 0.0
            log_return = (
                (cfg.drift - 0.5 * cfg.volatility ** 2) * dt
                + cfg.volatility * math.sqrt(dt) * correlated_z
                + jump
            )
            next_prices[symbol] = max(
                self._prices[symbol] * math.exp(log_return),
                EMERGENCY_PRICE_FLOOR,
            )

        self._validate(next_prices, now)
        self._commit(next_prices, now, elapsed, event)

    def _maybe_event(self, elapsed: float) -> _ActiveEvent | None:
        cfg = self._config.events
        probability = 1.0 - math.exp(-cfg.events_per_second * elapsed)
        if self._rng.random() >= probability:
            return None
        eligible = [s for s in self._symbols if self._cooldowns[s] <= 0.0]
        if not eligible:
            return None
        symbol = self._rng.choice(eligible)
        magnitude = self._rng.uniform(cfg.min_jump, cfg.max_jump)
        sign = 1.0 if self._rng.random() < 0.5 else -1.0
        return _ActiveEvent(symbol=symbol, log_jump=sign * magnitude)

    def _commit(
        self,
        next_prices: dict[str, float],
        now: datetime,
        elapsed: float,
        event: _ActiveEvent | None,
    ) -> None:
        self._prices = next_prices
        self._as_of = now
        for symbol in self._symbols:
            self._cooldowns[symbol] = max(0.0, self._cooldowns[symbol] - elapsed)
        if event is not None:
            self._cooldowns[event.symbol] = self._config.events.cooldown_seconds

        today = _trading_date(now)
        for symbol in self._symbols:
            bar = self._bars[symbol]
            if bar.trading_date != today:            # date rollover
                self._archive(symbol, bar)
                bar = _BarAccumulator(
                    today, bar.close, bar.close, bar.close, bar.close, 0.0
                )
                self._bars[symbol] = bar
            price = next_prices[symbol]
            bar.high = max(bar.high, price)
            bar.low = min(bar.low, price)
            bar.close = price
            bar.volume += self._tick_volume(symbol, elapsed)

    def _tick_volume(self, symbol: str, elapsed: float) -> float:
        cfg = self._config.symbols[symbol]
        fraction = elapsed / TRADING_SECONDS_PER_DAY
        noise = math.exp(self._rng.gauss(0.0, 0.3))   # bounded log-normal
        return cfg.base_daily_volume * fraction * noise

    def _archive(self, symbol: str, bar: _BarAccumulator) -> None:
        vwap = min(max((bar.open + bar.high + bar.low + bar.close) / 4.0,
                       bar.low), bar.high)
        self._archived.setdefault(symbol, {})[bar.trading_date] = EngineBar(
            symbol=symbol,
            trading_date=bar.trading_date,
            open=bar.open, high=bar.high, low=bar.low, close=bar.close,
            volume=max(1.0, round(bar.volume)),
            vwap=vwap,
        )

    def _validate(self, prices: dict[str, float], now: datetime) -> None:
        if set(prices) != set(self._symbols):
            raise AssertionError("engine must produce every configured symbol")
        for symbol, price in prices.items():
            if not math.isfinite(price) or price <= 0.0:
                raise AssertionError(f"invalid simulated price for {symbol}")
        if now < self._as_of:
            raise AssertionError("engine time moved backward")

    # ---- reads: no RNG draws, no mutation -------------------------------

    def snapshot(self, symbols: Sequence[str]) -> tuple[EnginePrice, ...]:
        return tuple(
            EnginePrice(s, self._prices[s], self._as_of)
            for s in symbols
            if s in self._prices
        )

    def daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> dict[str, EngineBar]:
        out: dict[str, EngineBar] = {}
        for symbol in symbols:
            bar = self._archived.get(symbol, {}).get(trading_date)
            if bar is not None:
                out[symbol] = bar
        return out
```

Notes on intent:

- The `EMERGENCY_PRICE_FLOOR` guards float underflow only; `_validate` still
  raises on non-finite math so configuration bugs surface instead of being
  clipped away.
- The current (incomplete) simulation date never appears in `daily_bars`
  output — only archived or synthetic completed bars — so a partial bar is
  never presented as EOD.
- The elapsed-time clamp means a laptop waking from sleep produces at most a
  five-second GBM step, not a multi-hour jump.

### 6.4 Synthetic history

Generated once at construction from per-symbol RNG streams derived with
SHA-256 (never Python's randomized `hash()`), so requesting history cannot
perturb the live path and history is identical for a given seed.

```python
class _SyntheticHistory:
    def __init__(self, config: SimulationConfig) -> None:
        self._config = config

    def generate(self, end_before: date) -> dict[str, dict[date, EngineBar]]:
        out: dict[str, dict[date, EngineBar]] = {}
        daily_dt = 1.0 / 252.0
        for symbol in sorted(self._config.symbols):
            cfg = self._config.symbols[symbol]
            rng = random.Random(_derive_history_seed(self._config.seed, symbol))
            bars: dict[date, EngineBar] = {}
            close = float(cfg.seed_price)     # chain ends at the live seed
            day = end_before
            for _ in range(self._config.history_days):
                day = day - timedelta(days=1)  # 24/7 simulation calendar
                log_return = (
                    (cfg.drift - 0.5 * cfg.volatility ** 2) * daily_dt
                    + cfg.volatility * math.sqrt(daily_dt) * rng.gauss(0.0, 1.0)
                )
                open_ = close / math.exp(log_return)
                spread = abs(rng.gauss(0.0, 0.5)) * cfg.volatility * math.sqrt(daily_dt)
                high = max(open_, close) * (1.0 + spread)
                low = min(open_, close) * max(1.0 - spread, 0.01)
                volume = cfg.base_daily_volume * math.exp(rng.gauss(0.0, 0.3))
                vwap = min(max((open_ + high + low + close) / 4.0, low), high)
                bars[day] = EngineBar(
                    symbol, day, open_, high, low, close,
                    max(1.0, round(volume)), vwap,
                )
                close = open_                  # walk backward in time
            out[symbol] = bars
        return out
```

Invariants `low <= min(open, close)` and `high >= max(open, close)` hold by
construction; a test asserts them anyway (§12).

## 7. Simulator adapter (`simulator.py`)

The adapter owns exactly one engine and one `asyncio.Lock`. Only the polling
service calls it; routes and SSE consumers read the cache, so the number of
API consumers can never advance or fork the simulated path.

```python
# backend/app/market/simulator.py
from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Sequence

from .clock import Clock, SystemClock
from .models import (
    CENT, BatchResult, DailyBar, DataRecency, PriceObservation,
)
from .simulation import (
    SIMULATION_TZ, EngineBar, PriceEngine, SimulationConfig,
)
from .symbols import normalize_symbols


def _bar_close_utc(trading_date: date) -> datetime:
    naive = datetime.combine(trading_date, time(16, 0))
    return naive.replace(tzinfo=SIMULATION_TZ).astimezone(tz=None).astimezone()
    # implementation detail: convert NY 16:00 to aware UTC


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
            p.symbol: PriceObservation(
                symbol=p.symbol,
                price=Decimal(str(p.price)).quantize(CENT),
                as_of=p.as_of,
                received_at=received_at,
                source=self.source,
                recency=DataRecency.SIMULATED,
                vendor_kind="simulated_tick",
            )
            for p in snapshot
        }
        return BatchResult(
            values=values, missing=frozenset(requested) - values.keys()
        )

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]:
        requested = normalize_symbols(symbols)
        async with self._lock:                     # coherent read; no step()
            engine_bars = self._engine.daily_bars(requested, trading_date)
        values = {
            s: _to_daily_bar(bar) for s, bar in engine_bars.items()
        }
        return BatchResult(
            values=values, missing=frozenset(requested) - values.keys()
        )

    async def aclose(self) -> None:
        return None


def _to_daily_bar(bar: EngineBar) -> DailyBar:
    q = lambda v: Decimal(str(v)).quantize(CENT)
    return DailyBar(
        symbol=bar.symbol,
        trading_date=bar.trading_date,
        open=q(bar.open), high=q(bar.high), low=q(bar.low), close=q(bar.close),
        volume=Decimal(str(int(bar.volume))),
        vwap=q(bar.vwap),
        as_of=_bar_close_utc(bar.trading_date),
        source="simulator",
        recency=DataRecency.SIMULATED,
        adjusted=True,
    )
```

Rounding happens here (presentation/portfolio policy) and never feeds back
into engine state — the engine keeps unrounded floats.

## 8. Massive adapter (`massive.py`)

One `httpx.AsyncClient`, created once, closed once in `aclose()`. One poll
cycle is exactly one HTTP request (the filtered Full Market Snapshot), which
keeps the free-tier budget math from MASSIVE_API.md valid:
`60_000 / 15_000 = 4` requests per minute against a five-per-minute budget.
No in-cycle retries — retries would invalidate that calculation (and
REVIEW.md's polling-budget finding stays resolved).

```python
# backend/app/market/massive.py
from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Sequence

import httpx

from .models import (
    CENT, BatchResult, DailyBar, DataRecency, PriceObservation,
)
from .provider import (
    MarketDataAuthenticationError,
    MarketDataEntitlementError,
    MarketDataProtocolError,
    MarketDataRateLimitError,
    MarketDataTransientError,
)
from .symbols import normalize_symbols

BASE_URL = "https://api.massive.com"
SNAPSHOT_PATH = "/v2/snapshot/locale/us/markets/stocks/tickers"
GROUPED_PATH = "/v2/aggs/grouped/locale/us/market/stocks/{date}"

_KIND_RECENCY_OVERRIDE = {
    "day_close": DataRecency.END_OF_DAY,
    "previous_close": DataRecency.END_OF_DAY,
}


def epoch_utc(value: int | None) -> datetime | None:
    """Handle seconds, milliseconds, microseconds, or nanoseconds."""
    if value is None:
        return None
    magnitude = abs(value)
    divisor = (
        1_000_000_000 if magnitude >= 10 ** 18
        else 1_000_000 if magnitude >= 10 ** 15
        else 1_000 if magnitude >= 10 ** 12
        else 1
    )
    return datetime.fromtimestamp(value / divisor, tz=UTC)


def selected_price(
    item: dict[str, Any]
) -> tuple[Decimal, datetime | None, str] | None:
    """MASSIVE_API.md precedence: lastTrade → min → day → prevDay."""
    candidates = (
        (item.get("lastTrade"), "p", "t", "last_trade"),
        (item.get("min"), "c", "t", "minute_close"),
        (item.get("day"), "c", None, "day_close"),
        (item.get("prevDay"), "c", None, "previous_close"),
    )
    for container, price_key, time_key, kind in candidates:
        if isinstance(container, dict) and container.get(price_key) is not None:
            raw_time = (
                container.get(time_key) if time_key else item.get("updated")
            )
            try:
                price = Decimal(str(container[price_key]))
            except (ArithmeticError, ValueError) as exc:
                raise MarketDataProtocolError(
                    f"unparseable {kind} price"
                ) from exc
            if price <= 0:
                raise MarketDataProtocolError(f"non-positive {kind} price")
            return price, epoch_utc(raw_time), kind
    return None


class MassiveMarketDataProvider:
    source = "massive"

    def __init__(
        self,
        api_key: str,
        timeout_seconds: float,
        recency: DataRecency = DataRecency.UNKNOWN,
        base_url: str = BASE_URL,
        client: httpx.AsyncClient | None = None,   # injectable for tests
    ) -> None:
        self._recency = recency
        self._client = client or httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_seconds),
            headers={
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "FinAlly/1.0",
            },
        )

    async def get_latest(
        self, symbols: Sequence[str]
    ) -> BatchResult[PriceObservation]:
        requested = normalize_symbols(symbols)
        payload = await self._get_json(
            SNAPSHOT_PATH,
            params={
                "tickers": ",".join(requested),
                "include_otc": "false",
            },
        )
        received_at = datetime.now(UTC)
        values: dict[str, PriceObservation] = {}
        for item in payload.get("tickers", []):
            symbol = item.get("ticker")
            if symbol not in requested:
                continue
            chosen = selected_price(item)
            if chosen is None:
                continue                     # partial batch, not zero price
            price, as_of, kind = chosen
            values[symbol] = PriceObservation(
                symbol=symbol,
                price=price.quantize(CENT),
                as_of=as_of,
                received_at=received_at,
                source=self.source,
                recency=_KIND_RECENCY_OVERRIDE.get(kind, self._recency),
                vendor_kind=kind,
            )
        return BatchResult(
            values=values, missing=frozenset(requested) - values.keys()
        )

    async def get_daily_bars(
        self, symbols: Sequence[str], trading_date: date
    ) -> BatchResult[DailyBar]:
        requested = normalize_symbols(symbols)
        payload = await self._get_json(
            GROUPED_PATH.format(date=trading_date.isoformat()),
            params={"adjusted": "true", "include_otc": "false"},
        )
        wanted = frozenset(requested)
        values: dict[str, DailyBar] = {}
        for row in payload.get("results", []):
            symbol = row.get("T")
            if symbol not in wanted or row.get("c") is None:
                continue
            q = lambda key: (
                Decimal(str(row[key])).quantize(CENT)
                if row.get(key) is not None else None
            )
            close = q("c")
            values[symbol] = DailyBar(
                symbol=symbol,
                trading_date=trading_date,
                open=q("o") or close, high=q("h") or close,
                low=q("l") or close, close=close,
                volume=(Decimal(str(row["v"])) if row.get("v") is not None
                        else None),
                vwap=q("vw"),
                as_of=epoch_utc(row.get("t")) or datetime.now(UTC),
                source=self.source,
                recency=DataRecency.END_OF_DAY,
                adjusted=True,
            )
        return BatchResult(
            values=values, missing=wanted - values.keys()
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # ---- transport and error mapping ------------------------------------

    async def _get_json(self, path: str, params: dict[str, str]) -> dict:
        try:
            response = await self._client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise MarketDataTransientError("Massive request timed out") from exc
        except httpx.HTTPError as exc:
            raise MarketDataTransientError(
                f"Massive transport error: {type(exc).__name__}"
            ) from exc

        self._raise_for_status(response)
        try:
            payload = response.json()
        except ValueError as exc:
            raise MarketDataProtocolError("Massive returned invalid JSON") from exc
        if payload.get("status") not in ("OK", "DELAYED"):
            raise MarketDataProtocolError(
                f"Massive response status: {payload.get('status')!r}"
            )
        return payload

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        code = response.status_code
        if code == 401:
            raise MarketDataAuthenticationError("Massive rejected the API key")
        if code == 403:
            raise MarketDataEntitlementError(
                "the configured Massive plan cannot use this endpoint"
            )
        if code == 429:
            raise MarketDataRateLimitError(
                "Massive rate limit exceeded",
                retry_after=_parse_retry_after(response.headers.get("Retry-After")),
            )
        if code >= 500:
            raise MarketDataTransientError(f"Massive server error {code}")
        if code >= 400:
            raise MarketDataProtocolError(f"unexpected Massive status {code}")


def _parse_retry_after(raw: str | None) -> float | None:
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None       # HTTP-date form: ignore, generic backoff applies
```

Security invariants: the key lives only in the client's default headers;
no exception message, log line, or URL ever includes it. Error messages are
built from status codes and fixed labels.

## 9. Provider factory (`factory.py`)

```python
# backend/app/market/factory.py
from __future__ import annotations

import random

from .config import MarketDataSettings
from .massive import MassiveMarketDataProvider
from .provider import MarketDataProvider
from .simulation import (
    DEFAULT_SYMBOL_CONFIGS, EventConfig, SimulationConfig,
)
from .simulator import SimulatedMarketDataProvider


def build_market_provider(settings: MarketDataSettings) -> MarketDataProvider:
    key = (settings.massive_api_key or "").strip()
    if key:
        return MassiveMarketDataProvider(
            api_key=key,
            timeout_seconds=settings.market_data_timeout_ms / 1_000,
            recency=settings.massive_data_recency,
        )
    seed = (
        settings.simulator_seed
        if settings.simulator_seed is not None
        else random.SystemRandom().randrange(2 ** 63)
    )
    return SimulatedMarketDataProvider(
        SimulationConfig(
            symbols=DEFAULT_SYMBOL_CONFIGS,
            events=EventConfig(),
            seed=seed,
            history_days=settings.simulator_history_days,
        )
    )
```

Selection happens exactly once, during FastAPI lifespan startup. There is
**no fallback** from Massive to the simulator on authentication, entitlement,
or transport failures — a configured key is an explicit operator choice, and
failing over would fabricate plausible but fictitious trade prices. Failures
surface through the health endpoint instead (§11.3).

## 10. Price cache (`cache.py`)

Single in-memory cache written only by the polling service; read by SSE,
routes, health, and trade execution. Freshness uses local `received_at`, not
vendor `as_of`, so a healthy 15-minute-delayed Massive feed never trips a
short staleness threshold; the `recency` field still exposes the delay.

```python
# backend/app/market/cache.py
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Iterable, Literal, Sequence

from .clock import Clock
from .models import BatchResult, DataRecency, PriceObservation

PriceStatus = Literal["pending", "available", "stale"]


@dataclass(frozen=True, slots=True)
class CachedPrice:
    symbol: str
    price: Decimal
    previous_price: Decimal
    as_of: datetime | None
    received_at: datetime
    source: str
    recency: DataRecency

    @property
    def direction(self) -> Literal["up", "down", "flat"]:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"


class PriceUnavailableError(Exception):
    """Raised when trading requests a price that is pending or stale."""

    def __init__(self, symbol: str, status: PriceStatus) -> None:
        super().__init__(f"price for {symbol} is {status}")
        self.symbol = symbol
        self.status = status


class PriceCache:
    def __init__(
        self, symbols: Sequence[str], stale_after_ms: int, clock: Clock
    ) -> None:
        self._symbols = tuple(symbols)
        self._stale_after = timedelta(milliseconds=stale_after_ms)
        self._clock = clock
        self._entries: dict[str, CachedPrice] = {}
        self._listeners: set[asyncio.Queue[list[CachedPrice]]] = set()

    # ---- writes (polling service only) -----------------------------------

    def apply(self, batch: BatchResult[PriceObservation]) -> list[CachedPrice]:
        """Merge a (possibly partial) batch. Returns entries whose price
        actually changed; those are pushed to SSE listeners.

        - unchanged price → refresh received_at only (stays fresh, no SSE)
        - changed price   → previous_price advances, listeners notified
        - missing symbol  → existing entry untouched (keeps aging)
        """
        changed: list[CachedPrice] = []
        for symbol, obs in batch.values.items():
            existing = self._entries.get(symbol)
            if existing is not None and existing.price == obs.price:
                entry = CachedPrice(
                    symbol=symbol,
                    price=existing.price,
                    previous_price=existing.previous_price,
                    as_of=obs.as_of,
                    received_at=obs.received_at,
                    source=obs.source,
                    recency=obs.recency,
                )
            else:
                entry = CachedPrice(
                    symbol=symbol,
                    price=obs.price,
                    previous_price=(
                        existing.price if existing is not None else obs.price
                    ),
                    as_of=obs.as_of,
                    received_at=obs.received_at,
                    source=obs.source,
                    recency=obs.recency,
                )
                changed.append(entry)
            self._entries[symbol] = entry
        if changed:
            self._notify(changed)
        return changed

    def _notify(self, changed: list[CachedPrice]) -> None:
        for queue in self._listeners:
            queue.put_nowait(changed)     # unbounded demo queues; see note

    # ---- reads ------------------------------------------------------------

    def get(self, symbol: str) -> CachedPrice | None:
        return self._entries.get(symbol)

    def snapshot(self) -> list[CachedPrice]:
        return [
            self._entries[s] for s in self._symbols if s in self._entries
        ]

    def status(self, symbol: str) -> PriceStatus:
        entry = self._entries.get(symbol)
        if entry is None:
            return "pending"
        age = self._clock.now_utc() - entry.received_at
        return "available" if age <= self._stale_after else "stale"

    def all_fresh(self) -> bool:
        return all(self.status(s) == "available" for s in self._symbols)

    def fresh_price(self, symbol: str) -> CachedPrice:
        """One immutable observation for a trade transaction. The caller uses
        this exact value throughout the transaction; it never re-reads."""
        status = self.status(symbol)
        if status != "available":
            raise PriceUnavailableError(symbol, status)
        return self._entries[symbol]

    # ---- SSE pub/sub -------------------------------------------------------

    def subscribe(self) -> asyncio.Queue[list[CachedPrice]]:
        queue: asyncio.Queue[list[CachedPrice]] = asyncio.Queue()
        self._listeners.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[list[CachedPrice]]) -> None:
        self._listeners.discard(queue)
```

The API layer maps `PriceUnavailableError` to `PRICE_UNAVAILABLE` (`409`),
and watchlist responses derive `price_status` from `PriceCache.status()`
(with `"unavailable"` reserved for data-source errors reported by the
service's health state, if the team chooses to distinguish it from `stale`).

Backpressure note: queues are unbounded, matching the MVP's explicit "no
complex backpressure" scope. Update batches are small (≤10 entries) and slow
consumers are disconnected browsers whose generators get cancelled by the
server, which unsubscribes them in `finally`.

## 11. Polling service, SSE, health, and wiring

### 11.1 `MarketDataService`

One background task, at most one request in flight, next cycle scheduled only
after the current call finishes — overlap is structurally impossible. Always
polls **all ten** supported symbols; the watchlist is a UI preference only.

```python
# backend/app/market/service.py
from __future__ import annotations

import asyncio
import logging
import random
from typing import Sequence

from .cache import PriceCache
from .clock import Clock
from .provider import (
    MarketDataError, MarketDataProvider, MarketDataRateLimitError,
)

logger = logging.getLogger("finally.market")

BACKOFF_FACTOR = 2.0
BACKOFF_MAX_SECONDS = 60.0
JITTER_FRACTION = 0.2


class MarketDataService:
    def __init__(
        self,
        provider: MarketDataProvider,
        cache: PriceCache,
        symbols: Sequence[str],
        poll_interval_ms: int,
        clock: Clock,
    ) -> None:
        self._provider = provider
        self._cache = cache
        self._symbols = tuple(symbols)
        self._interval = poll_interval_ms / 1_000
        self._clock = clock
        self._task: asyncio.Task[None] | None = None
        self._consecutive_failures = 0
        self._retry_after_hint: float | None = None
        self._last_error: str | None = None

    async def start(self) -> None:
        await self._poll_once()          # populate cache before first sleep
        self._task = asyncio.create_task(self._run(), name="market-data-poll")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._provider.aclose()

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self._next_delay())
            await self._poll_once()

    def _next_delay(self) -> float:
        if self._consecutive_failures == 0:
            return self._interval
        backoff = min(
            self._interval * (BACKOFF_FACTOR ** self._consecutive_failures),
            BACKOFF_MAX_SECONDS,
        )
        if self._retry_after_hint is not None:
            backoff = max(backoff, self._retry_after_hint)   # honor Retry-After
        jitter = backoff * JITTER_FRACTION
        return backoff + random.uniform(-jitter, jitter)

    async def _poll_once(self) -> None:
        try:
            batch = await self._provider.get_latest(self._symbols)
        except MarketDataRateLimitError as exc:
            self._note_failure(str(exc), retry_after=exc.retry_after)
        except MarketDataError as exc:
            self._note_failure(str(exc))
        except Exception:
            logger.exception("unexpected market data failure")
            self._note_failure("unexpected provider failure")
        else:
            self._cache.apply(batch)     # partial batches apply valid members
            self._consecutive_failures = 0
            self._retry_after_hint = None
            self._last_error = None
            if batch.missing:
                logger.warning(
                    "poll missing symbols: %s", ",".join(sorted(batch.missing))
                )

    def _note_failure(
        self, message: str, retry_after: float | None = None
    ) -> None:
        self._consecutive_failures += 1
        self._retry_after_hint = retry_after
        self._last_error = message
        logger.warning(
            "market data poll failed (attempt %d): %s",
            self._consecutive_failures, message,
        )
```

Behavior matrix (matches MARKET_INTERFACE.md rules 4–7 and MASSIVE_API.md's
failure table):

| Poll outcome | Cache effect | Next cycle |
| --- | --- | --- |
| Full batch, prices changed | changed entries updated + SSE notified | normal interval |
| Full batch, no changes | `received_at` refreshed, no SSE event | normal interval |
| Partial batch | present symbols updated; missing keep old value **and old age** | normal interval |
| Rate limited (`429`) | untouched | max(backoff, `Retry-After`) + jitter |
| Auth/entitlement/transient/protocol error | untouched; last-good values age toward stale | exponential backoff + jitter, capped 60 s |

There is never an immediate in-cycle retry. Once `PRICE_STALE_AFTER_MS`
elapses without a successful refresh, entries report `stale` and trading
returns `PRICE_UNAVAILABLE` — but SSE keeps streaming the last-good snapshot
so the UI stays alive and the connection indicator tells the story.

### 11.2 SSE endpoint

```python
# backend/app/api/stream.py
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ..market.cache import CachedPrice, PriceCache

router = APIRouter()
HEARTBEAT_SECONDS = 15.0


def _price_payload(entry: CachedPrice) -> dict:
    timestamp = entry.as_of or entry.received_at   # vendor time preferred
    return {
        "ticker": entry.symbol,
        "price": float(entry.price),
        "previous_price": float(entry.previous_price),
        "timestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "direction": entry.direction,
    }


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.get("/api/stream/prices")
async def stream_prices(request: Request) -> StreamingResponse:
    cache: PriceCache = request.app.state.price_cache

    async def generate():
        queue = cache.subscribe()
        try:
            snapshot = [_price_payload(e) for e in cache.snapshot()]
            yield _sse("snapshot", {"prices": snapshot})
            while True:
                try:
                    changed = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_SECONDS
                    )
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                # coalesce anything queued behind it into one batched event
                while not queue.empty():
                    changed = _merge_latest(changed, queue.get_nowait())
                yield _sse(
                    "price_update",
                    {"prices": [_price_payload(e) for e in changed]},
                )
        finally:
            cache.unsubscribe(queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _merge_latest(
    current: list[CachedPrice], newer: list[CachedPrice]
) -> list[CachedPrice]:
    merged = {e.symbol: e for e in current}
    merged.update({e.symbol: e for e in newer})
    return list(merged.values())
```

Contract recap (PLAN.md §6): `snapshot` is sent once per connection — initial
connect and every `EventSource` reconnect — with all ten tickers.
`price_update` carries only tickers whose price changed, so the frontend's
flash animation never fires spuriously. A comment heartbeat goes out after
15 idle seconds. No `Last-Event-ID`, no replay.

### 11.3 Health

```python
@router.get("/api/health")
async def health(request: Request) -> dict:
    cache: PriceCache = request.app.state.price_cache
    return {
        "status": "ok",
        "market_data": "ready" if cache.all_fresh() else "starting",
        "llm": request.app.state.llm_status,   # owned by the LLM module
    }
```

With a configured Massive key that fails (bad key, wrong plan), the cache
never fills, `market_data` stays `"starting"`, and `MarketDataService.
last_error` is available for logs/diagnostics — the system does **not**
silently switch to the simulator.

### 11.4 FastAPI lifespan wiring

```python
# backend/app/main.py (excerpt)
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .market.cache import PriceCache
from .market.clock import SystemClock
from .market.config import MarketDataSettings
from .market.factory import build_market_provider
from .market.service import MarketDataService
from .market.symbols import SUPPORTED_SYMBOLS


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = MarketDataSettings.from_env()     # see §2 validation
    clock = SystemClock()
    provider = build_market_provider(settings)
    cache = PriceCache(SUPPORTED_SYMBOLS, settings.stale_after_ms, clock)
    service = MarketDataService(
        provider=provider,
        cache=cache,
        symbols=SUPPORTED_SYMBOLS,
        poll_interval_ms=settings.active_poll_interval_ms,
        clock=clock,
    )
    app.state.price_cache = cache
    app.state.market_service = service
    await service.start()
    try:
        yield
    finally:
        await service.stop()      # cancel + await task, then provider.aclose()
```

Startup populates the cache immediately (before the first sleep), so with the
simulator the UI has prices within milliseconds; with Massive, after the first
snapshot round-trip. Shutdown is explicit and leaves no task running.

### 11.5 How trading consumes this subsystem

Trade execution (designed elsewhere) interacts with market data through
exactly one call: `cache.fresh_price(symbol)`. It captures that immutable
`CachedPrice` once, uses `entry.price` for the entire serialized SQLite
transaction, and never re-reads mid-transaction. `PriceUnavailableError` maps
to the `PRICE_UNAVAILABLE` / `409` envelope.

## 12. Test plan

Layout: `backend/tests/market/`. All tests use `ManualClock` and fixed seeds;
none sleeps on real time.

### 12.1 Provider contract suite (parametrized over both providers)

One suite runs against `SimulatedMarketDataProvider` and against
`MassiveMarketDataProvider` backed by `httpx.MockTransport`:

- symbol normalization: `" aapl "` → `AAPL`; duplicates de-duplicated
  preserving order; `""` → `ValueError`; `"IBM"` → `UnsupportedSymbolError`
  raised **before** any I/O (mock transport asserts zero requests);
- every present datetime is aware UTC; every price is a positive `Decimal`
  with cent quantization;
- `BatchResult` reports every absent requested symbol in `missing`, and a
  symbol never appears in both maps;
- `get_daily_bars` never substitutes a neighboring date: exact-date miss →
  `missing`.

### 12.2 Simulator determinism and numerics

```python
def test_same_seed_same_sequence():
    start = datetime(2026, 7, 6, 12, 0, tzinfo=UTC)
    def run() -> list[float]:
        engine = PriceEngine(config_with(seed=42), start)
        out = []
        now = start
        for _ in range(200):
            now += timedelta(milliseconds=500)
            engine.step(now)
            out.extend(p.price for p in engine.snapshot(SUPPORTED_SYMBOLS))
        return out
    assert run() == run()                      # exact, not approximate
```

Also: different seeds diverge; `snapshot()` between steps changes nothing
(reads consume no RNG); 200k accelerated steps keep every price finite and
positive; empirical correlations over a large fixed sample are positive
market-wide and higher intra-sector; `events_per_second=0` yields zero jumps
while a scripted RNG yields a jump inside `[0.02, 0.05]` log-return magnitude
respecting cooldown; a 6-hour gap between steps is clamped to 5 seconds;
rounding at the adapter never changes subsequent engine output; daily bars
satisfy `low <= min(open, close) <= max(open, close) <= high`; generating
history does not alter the live path; the current simulation date is missing
from `get_daily_bars`.

### 12.3 Massive adapter (MockTransport fixtures)

- one `get_latest` for ten symbols produces exactly one HTTP request with the
  exact comma-joined `tickers` value and `include_otc=false`;
- price precedence: fixtures with only `min`, only `day`, only `prevDay`
  select the right field, `vendor_kind`, and recency override;
- timestamp unit detection: seconds/ms/µs/ns fixtures map to the same UTC
  instant;
- 9-of-10 response → `missing == {"NFLX"}`;
- `401`→`MarketDataAuthenticationError`, `403`→entitlement, `429` with
  `Retry-After: 30` → rate-limit error carrying `30.0`, `503`→transient,
  malformed JSON / `status: "ERROR"` → protocol error;
- no exception message contains the test API key (assert on `str(exc)`).

### 12.4 Cache

- unchanged price refreshes `received_at`, keeps `previous_price`, and does
  **not** notify subscribers;
- changed price advances `previous_price`, notifies, and `direction` is
  correct for up/down/flat;
- partial batch leaves missing entries untouched (value **and** age);
- `status()` walks pending → available → stale as `ManualClock` advances past
  `stale_after_ms`; `fresh_price()` raises for pending and stale;
- `all_fresh()` is false until all ten symbols have fresh entries.

### 12.5 Service

- a provider stub slower than the interval never sees overlapping calls
  (assert max in-flight == 1);
- failure sequence produces exponentially growing delays with jitter bounds,
  capped at 60 s; `Retry-After: 120` dominates the computed backoff;
- failed polls do not touch the cache; the next success resets the backoff;
- `start()` fills the cache before the task's first sleep; `stop()` cancels,
  awaits, and calls `aclose()` exactly once (no leaked task — assert via
  `asyncio.all_tasks()`).

### 12.6 Factory and SSE

- key `"  "` (whitespace) → simulator; `"abc"` → Massive; recency defaults to
  `unknown`;
- SSE integration test with `httpx.AsyncClient(app=...)`: first event is a
  `snapshot` with ten entries; a cache change yields one `price_update`
  containing only changed tickers; 15 idle seconds (manual timeout trigger)
  yields a heartbeat comment; client disconnect unsubscribes the queue.

## 13. Design decisions and open items

Decisions made by this document (all consistent with the contracts):

1. `MASSIVE_DATA_RECENCY` labels snapshot data, but `day_close` /
   `previous_close` fallbacks are always labeled `end_of_day` regardless —
   a previous-day close is never presented as live.
2. Massive `status: "DELAYED"` is accepted alongside `"OK"` (delayed plans
   return it); anything else is a protocol error.
3. The production simulator seed is drawn from `SystemRandom` and logged once
   at startup, so any interesting run can be replayed by setting
   `SIMULATOR_SEED`.
4. SSE prices serialize as JSON numbers (two-decimal `Decimal` → `float`),
   matching the examples in PLAN.md §6.

Open items for the team:

- whether watchlist `price_status: "unavailable"` (data-source error) should
  be surfaced distinctly from `"stale"` using `MarketDataService.last_error`,
  or collapsed into `"stale"` for the MVP;
- `SIMULATOR_SEED`, `SIMULATOR_HISTORY_DAYS`, and `MASSIVE_DATA_RECENCY` are
  new optional env vars introduced here — they should be added to
  `.env.example` and PLAN.md §5 when implementation lands;
- `get_daily_bars` has no consumer in the MVP UI yet (charts fill from SSE);
  it is implemented because the interface contract requires it and it enables
  future historical charts.
