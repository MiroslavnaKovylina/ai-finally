# Market Data Component — Completion Summary

The market-data backend is complete and integrated into the FastAPI application. It provides one source-neutral contract for simulated and Massive market data, polls all ten supported symbols into an in-memory cache, streams price changes over SSE, and reports readiness through the health endpoint.

## Delivered scope

- A self-contained `backend/app/market/` package with validated domain models, symbol normalization, provider protocol, typed errors, configuration, provider factory, cache, polling service, and injectable clock.
- Exactly ten supported equities: `AAPL`, `GOOGL`, `MSFT`, `AMZN`, `TSLA`, `NVDA`, `META`, `JPM`, `V`, and `NFLX`.
- Environment-driven provider selection: a non-blank `MASSIVE_API_KEY` selects Massive; otherwise the application uses the built-in simulator. The backend does not silently fall back to simulated data when a configured Massive provider fails.
- FastAPI lifespan integration that builds the provider and cache, performs an initial poll, starts one background polling task, and closes the task and provider cleanly at shutdown.
- `GET /api/stream/prices`, an SSE feed that sends an initial `snapshot`, subsequent `price_update` batches, and 15-second heartbeat comments. Updates are coalesced by symbol and subscribers are removed on disconnect.
- `GET /api/health`, which reports market data as `ready` only when all ten cached prices are fresh; otherwise it reports `starting`.

## Provider contract and data model

Both providers implement the same asynchronous `MarketDataProvider` protocol:

- `get_latest(symbols)` returns source-neutral `PriceObservation` values and explicitly identifies missing symbols.
- `get_daily_bars(symbols, trading_date)` returns exact-date `DailyBar` values and explicit misses.
- `aclose()` owns provider cleanup.

Prices use positive, finite `Decimal` values rounded to cents. Timestamps are validated as UTC-aware, and observations carry source, recency, vendor kind, vendor observation time, and local receipt time. The receipt time is the cache freshness basis. Symbol input is trimmed, uppercased, de-duplicated in stable order, and rejected before provider I/O if unsupported.

## Simulator

The default provider uses a deterministic seeded geometric-Brownian-motion engine. It includes per-symbol drift and volatility, shared market and sector factors, idiosyncratic movement, occasional bounded jump events with cooldowns, a five-second elapsed-time clamp, and a positive emergency price floor.

The simulator also maintains daily OHLCV/VWAP bars and generates configurable synthetic history without changing the future live-price path. Production runs generate and log a replayable random seed unless `SIMULATOR_SEED` is supplied; tests use fixed seeds.

## Massive integration

The Massive provider uses one filtered full-market snapshot request per polling cycle for all requested symbols and one grouped daily-aggregate request for exact-date history. Snapshot price precedence is:

1. last trade
2. minute close
3. current-day close
4. previous-day close

The adapter accepts Massive timestamps in seconds, milliseconds, microseconds, or nanoseconds; quantizes prices at the boundary; preserves partial results as explicit misses; and marks day/previous-close fallbacks as end-of-day data. API keys are sent as bearer authorization and are never included in raised error messages.

HTTP and payload failures are mapped into authentication, entitlement, rate-limit, transient, and protocol errors. `Retry-After` hints from rate limits are passed to the polling service.

## Cache and polling behavior

`PriceCache` tracks the latest and previous price, movement direction, source metadata, and freshness for every supported symbol. Missing symbols do not refresh old entries; unchanged observations refresh freshness without emitting a price-change event. Consumers can request only fresh prices, take ordered snapshots, or subscribe to change batches.

`MarketDataService` performs an immediate startup poll and then polls serially, so slow provider calls never overlap. Failed polls leave the cache untouched. Retries use exponential backoff with ±20% jitter, capped at 60 seconds, while a provider `Retry-After` value acts as a hard minimum. A successful poll resets failure state and backoff.

## Configuration

The implemented environment settings are:

| Variable | Default | Purpose |
| --- | ---: | --- |
| `MASSIVE_API_KEY` | unset | Enables the Massive provider when non-blank |
| `MASSIVE_POLL_INTERVAL_MS` | `15000` | Massive polling cadence (four requests/minute by default) |
| `MARKET_DATA_INTERVAL_MS` | `500` | Simulator polling cadence |
| `MARKET_DATA_TIMEOUT_MS` | `5000` | Massive HTTP timeout |
| `PRICE_STALE_AFTER_MS` | 2× active interval | Cache freshness limit; an explicit value must exceed the active poll interval |
| `MASSIVE_DATA_RECENCY` | `unknown` | Snapshot metadata: `real_time`, `delayed`, or `unknown` |
| `SIMULATOR_SEED` | random | Optional replayable simulator seed |
| `SIMULATOR_HISTORY_DAYS` | `30` | Number of synthetic daily-history entries per symbol; zero is valid |

Invalid intervals, timeout, staleness, recency, seed, and history values fail fast during startup.

## Verification

The market-data test suite passes in full (`uv run pytest tests/market -q`). Coverage includes models and settings, symbol validation, deterministic simulation and history, cache freshness and pub/sub, Massive parsing and error mapping, provider selection, polling lifecycle and backoff, SSE behavior and cleanup, application lifespan cleanup, and health readiness.

The original implementation-level documents have been retained under `planning/archiv/`:

- `MARKET_DATA_DESIGN.md`
- `MARKET_INTERFACE.md`
- `MARKET_SIMULATOR.md`
- `MASSIVE_API.md`

## Boundaries

This component supplies market prices, historical bars, cache access, streaming, and readiness. Portfolio valuation and trade execution may consume `PriceCache`, but are outside this component. Frontend watchlist rendering, sparklines, and price-flash behavior are also separate work.
