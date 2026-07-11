# Backend — Developer Guide

## Project Setup

```bash
cd backend
uv sync --group dev   # Install all dependencies including test/lint tools
```

## Market Data API

The market data subsystem lives in `app/market/`. Public exports (`app/market/__init__.py`):

```python
from app.market import (
    PriceCache, CachedPrice, PriceUnavailableError,
    MarketDataService, MarketDataProvider, build_market_provider,
    MarketDataSettings, SUPPORTED_SYMBOLS, normalize_symbols, UnsupportedSymbolError,
    PriceObservation, BatchResult, DailyBar, DataRecency,
)
```

### Core Types

- **`SUPPORTED_SYMBOLS`** — `tuple[str, ...]` of the ten supported tickers.
  **`normalize_symbols(seq) -> list[str]`** trims/uppercases and validates, raising
  **`UnsupportedSymbolError`** for anything unsupported.

- **`CachedPrice`** — Immutable price entry. Fields: `symbol`, `price: Decimal`,
  `previous_price: Decimal`, `as_of`, `received_at`, `source`, `recency`, plus a
  `.direction` ("up"/"down"/"flat") property.

- **`PriceCache`** — In-memory cache built from `SUPPORTED_SYMBOLS`, a staleness
  threshold, and a clock. The live instance is at `app.state.price_cache`. Key methods:
  - `fresh_price(symbol) -> CachedPrice` — raises `PriceUnavailableError(symbol, status)`
    if not fresh. Use this for trades.
  - `status(symbol) -> "pending" | "available" | "stale"` and `get(symbol) -> CachedPrice | None` — use for watchlist `price_status`.
  - `snapshot() -> list[CachedPrice]`, `all_fresh() -> bool`.

- **`MarketDataProvider`** — Provider interface implemented by the simulator and the
  Massive client. **`build_market_provider(settings)`** returns the Massive provider when
  `MASSIVE_API_KEY` is set, otherwise the simulator.

- **`MarketDataService`** — Background poller that writes provider observations into the
  `PriceCache`. Lifecycle: `await service.start()` / `await service.stop()`, wired in
  `app/main.py`'s lifespan.

### SSE Streaming

The stream endpoint is provided by `app/api/stream.py` (registered in `app/main.py`):

```
GET /api/stream/prices   # text/event-stream
```

### Supported Tickers

AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX. Seed prices and per-ticker
simulator parameters live within `app/market/` (see the simulator provider module).

## Running Tests

```bash
uv run pytest -q                    # All tests
uv run pytest --cov=app             # With coverage
uv run ruff check app tests         # Lint
uv run mypy app                     # Type-check (strict)
```
