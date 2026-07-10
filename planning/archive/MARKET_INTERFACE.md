# Unified market-data interface

## Purpose

Application code must consume one source-neutral Python API. If the trimmed
`MASSIVE_API_KEY` value is non-empty, the factory selects Massive; otherwise it
selects the deterministic simulator. Routes, trade execution, the price cache,
and SSE code must not import either concrete provider.

This contract covers:

- latest prices for a batch of symbols;
- completed end-of-day OHLC bars for a batch of symbols;
- explicit partial results and provider failures;
- actual vendor observation time separately from local receipt time.

See [MASSIVE_API.md](MASSIVE_API.md) for vendor details and
[MARKET_SIMULATOR.md](MARKET_SIMULATOR.md) for simulator mechanics.

## Proposed package

```text
backend/app/market/
├── __init__.py
├── models.py          # source-neutral immutable value objects
├── provider.py        # protocol and project exception hierarchy
├── massive.py         # Massive REST adapter and response parsing
├── simulator.py       # simulator adapter
├── simulation.py      # pure price engine and daily-bar accumulator
├── factory.py         # environment-driven provider selection
├── cache.py           # latest/previous price and freshness
└── service.py         # polling task, backoff, lifecycle, and cache writes
```

`simulation.py` stays pure and independent from asyncio. This makes numerical
behavior testable without sleeping.

## Models and protocol

Use `Decimal` at the provider boundary and for all portfolio calculations.
Massive JSON numbers and simulator floats must be converted with
`Decimal(str(value))`, then rounded according to the application's money
policy. Keep internal simulator state as unrounded floats to avoid quantization
distorting the stochastic process.

```python
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from types import TracebackType
from typing import Generic, Mapping, Protocol, Sequence, TypeVar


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
    as_of: datetime | None
    received_at: datetime
    source: str
    recency: DataRecency
    vendor_kind: str  # last_trade, minute_close, day_close, etc.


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


class MarketDataProvider(Protocol):
    source: str

    async def get_latest(
        self,
        symbols: Sequence[str],
    ) -> BatchResult[PriceObservation]: ...

    async def get_daily_bars(
        self,
        symbols: Sequence[str],
        trading_date: date,
    ) -> BatchResult[DailyBar]: ...

    async def aclose(self) -> None: ...
```

All present timestamps are timezone-aware UTC. `as_of` is when the vendor says the
trade/bar occurred; `received_at` is when this process successfully received
the batch. It may be `None` when a snapshot fallback has no vendor timestamp.
This distinction is essential for 15-minute-delayed plans.

The interface returns a batch rather than one symbol at a time. Implementations
must normalize symbols by trimming and uppercasing, de-duplicate while
preserving request order, and reject unsupported symbols before I/O.

`get_daily_bars` returns completed bars for the exact date. It does not silently
substitute the preceding trading day. A missing exact-date bar is represented
in `BatchResult.missing`.

## Exceptions

```python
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
```

Validation errors such as an empty or unsupported symbol should be `ValueError`
or a dedicated domain error and occur before calling the provider. Exception
messages must never include the Massive key, authorization header, or full
authenticated URL.

## Provider selection

Selection happens once during FastAPI lifespan startup:

```python
def build_market_provider(settings: Settings) -> MarketDataProvider:
    key = (settings.massive_api_key or "").strip()
    if key:
        return MassiveMarketDataProvider(
            api_key=key,
            timeout_seconds=settings.market_data_timeout_ms / 1_000,
            recency=settings.massive_data_recency,
        )
    return SimulatedMarketDataProvider(
        config=simulation_config(settings),
    )
```

`MASSIVE_DATA_RECENCY` should be configured as `real_time`, `delayed`, or
`unknown`; an API key alone cannot reveal the account's contract. Default it to
`unknown`, not `real_time`. This setting is metadata and does not alter Massive
entitlements.

Do not fall back to the simulator after a Massive authentication, entitlement,
or transport failure. Presence of the key is an explicit operator choice.
Failing over would create plausible but fictitious trade prices without making
the source change obvious.

## Polling service and cache contract

The provider retrieves data; `MarketDataService` owns scheduling and cache
updates:

```text
provider.get_latest(all supported symbols)
        │
        ▼
validate complete/partial batch
        │
        ▼
PriceCache.apply(batch)
        ├── refresh received_at even when price is unchanged
        ├── advance previous_price only when price changes
        └── notify SSE publisher only about changed prices
```

Rules:

1. There is one polling task and at most one request in flight.
2. The service always polls all ten supported symbols. Watchlist membership is
   a UI preference and does not control retrieval.
3. Massive uses `MASSIVE_POLL_INTERVAL_MS`; the simulator uses
   `MARKET_DATA_INTERVAL_MS`.
4. Schedule the next cycle after the current call finishes. Never overlap slow
   calls.
5. Do not immediately retry a failed request. Back off future cycles with
   bounded exponential delay and jitter; honor a longer `Retry-After`.
6. Keep last-good values after errors, but do not refresh their receipt time.
   Once `PRICE_STALE_AFTER_MS` elapses they become unavailable for trading.
7. Apply valid members of a partial batch. Missing members retain their
   existing value and age.
8. Shutdown cancels and awaits the polling task, then calls `provider.aclose()`.

Cache freshness uses local `received_at`, not vendor `as_of`. Otherwise a
healthy 15-minute-delayed feed would always fail a short staleness threshold.
The `recency` field still makes that delay visible to API consumers. Trading
must capture one fresh cached observation and use that same immutable value
throughout its database transaction.

The cache-facing model can add application state without contaminating the
provider contract:

```python
@dataclass(frozen=True, slots=True)
class CachedPrice:
    symbol: str
    price: Decimal
    previous_price: Decimal
    as_of: datetime | None
    received_at: datetime
    source: str
    recency: DataRecency
```

The SSE timestamp should be `as_of` when present and otherwise `received_at`;
health and stale calculations use `received_at`. If the frontend needs to display feed delay, expose both.

## Massive adapter

`MassiveMarketDataProvider.get_latest` makes exactly one request:

```http
GET /v2/snapshot/locale/us/markets/stocks/tickers
    ?tickers=AAPL,GOOGL,MSFT,AMZN,TSLA,NVDA,META,JPM,V,NFLX
    &include_otc=false
```

It applies the price precedence and error mapping in
[MASSIVE_API.md](MASSIVE_API.md). `get_daily_bars` makes one grouped daily
request and filters the result locally.

The adapter owns one `httpx.AsyncClient`, created once and closed once. A poll
cycle is one HTTP attempt. Tests must assert the request count, exact ticker
query, missing-symbol behavior, optional-field fallbacks, timestamp unit
conversion, and `401`/`403`/`429`/`5xx` mappings.

## Simulator adapter

The adapter wraps the pure engine described in
[MARKET_SIMULATOR.md](MARKET_SIMULATOR.md). Each `get_latest` call advances the
engine once using its injected clock and returns one coherent snapshot under a
lock. Only the polling service calls providers; routes and SSE consumers read
the cache. This prevents the number of API consumers from changing the path.

## Required tests

- Both providers satisfy the same contract test suite.
- Symbol normalization, stable ordering, de-duplication, and unsupported
  symbols are identical.
- Batch results explicitly report every absent requested symbol.
- All present datetimes are aware and UTC; prices are positive `Decimal`s.
- One Massive poll cycle produces one HTTP request for ten symbols.
- No overlapping calls occur when a provider is slower than its interval.
- An unchanged value refreshes cache freshness without producing an SSE price
  update.
- Partial and failed polls do not refresh missing/failed cache entries.
- Provider factory selects Massive only for a non-whitespace key.
- Fixed simulator seed, clock, and step sequence produce exact repeatable
  output.

