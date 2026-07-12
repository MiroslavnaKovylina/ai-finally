# FinAlly — AI Trading Workstation

## Project Specification

## 1. Vision

FinAlly (Finance Ally) is a visually stunning AI-powered trading workstation that streams live market data, lets users trade a simulated portfolio, and integrates an LLM chat assistant that can analyze positions and execute trades on the user's behalf. It looks and feels like a modern Bloomberg terminal with an AI copilot.

This is the capstone project for an agentic AI coding course. It is built entirely by Coding Agents demonstrating how orchestrated AI agents can produce a production-quality full-stack application. Agents interact through files in `planning/`.

## 2. User Experience

### First Launch

The user runs a single Docker command (or a provided start script) and opens `http://localhost:8000`. An optional host start script may open the browser automatically. No login, no signup. They immediately see:

- A watchlist of 10 default tickers with live-updating prices in a grid
- $10,000 in virtual cash
- A dark, data-rich trading terminal aesthetic
- An AI chat panel ready to assist

### What the User Can Do

- **Watch prices stream** — prices flash green (uptick) or red (downtick) with subtle CSS animations that fade
- **View sparkline mini-charts** — price action beside each ticker in the watchlist, accumulated on the frontend from the SSE stream since page load (sparklines fill in progressively)
- **Click a ticker** to see a larger detailed chart in the main chart area
- **Buy and sell shares** — market orders only, instant fill at current price, no fees, no confirmation dialog
- **Monitor their portfolio** — a heatmap (treemap) showing positions sized by weight and colored by P&L, plus a P&L chart tracking total portfolio value over time
- **View a positions table** — ticker, quantity, average cost, current price, unrealized P&L, % change
- **Chat with the AI assistant** — ask about their portfolio, get analysis, and have the AI execute trades and manage the watchlist through natural language
- **Manage the watchlist** — add/remove any of the ten supported tickers manually or via the AI chat

### Visual Design

- **Dark theme**: backgrounds around `#0d1117` or `#1a1a2e`, muted gray borders, no pure black
- **Price flash animations**: brief green/red background highlight on price change, fading over ~500ms via CSS transitions
- **Connection status indicator**: a small colored dot (green = connected, yellow = reconnecting, red = disconnected) visible in the header
- **Professional, data-dense layout**: inspired by Bloomberg/trading terminals — every pixel earns its place
- **Responsive but desktop-first**: optimized for wide screens, functional on tablet

### Color Scheme
- Accent Yellow: `#ecad0a`
- Blue Primary: `#209dd7`
- Purple Secondary: `#753991` (submit buttons)

## 3. Architecture Overview

### Single Container, Single Port

```
┌─────────────────────────────────────────────────┐
│  Docker Container (port 8000)                   │
│                                                 │
│  FastAPI (Python/uv)                            │
│  ├── /api/*          REST endpoints             │
│  ├── /api/stream/*   SSE streaming              │
│  └── /*              Static file serving         │
│                      (Next.js export)            │
│                                                 │
│  SQLite database (bind-mounted)                 │
│  Background task: market data polling/sim        │
└─────────────────────────────────────────────────┘
```

- **Frontend**: Next.js with TypeScript, built as a static export (`output: 'export'`), served by FastAPI as static files
- **Backend**: FastAPI (Python), managed as a `uv` project
- **Database**: SQLite, single file at `db/finally.db`, bind-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE) — simpler than WebSockets, one-way server→client push, works everywhere
- **AI integration**: LiteLLM → OpenRouter (Cerebras for fast inference), with structured outputs for trade execution
- **Market data**: Environment-variable driven — simulator by default, real data via Massive API if key provided
- **Runtime**: One application process with one Uvicorn worker

### Why These Choices

| Decision | Rationale |
|---|---|
| SSE over WebSockets | One-way push is all we need; simpler, no bidirectional complexity, universal browser support |
| Static Next.js export | Single origin, no CORS issues, one port, one container, simple deployment |
| SQLite over Postgres | No auth = no multi-user = no need for a database server; self-contained, zero config |
| Single Docker container | Students run one command; no docker-compose for production, no service orchestration |
| uv for Python | Fast, modern Python project management; reproducible lockfile; what students should learn |
| Market orders only | Eliminates order book, limit order logic, partial fills — dramatically simpler portfolio math |

---

## 4. Directory Structure

```
finally/
├── frontend/                 # Next.js TypeScript project (static export)
├── backend/                  # FastAPI uv project (Python)
│   ├── app/                  # Application package
│   │   ├── api/              # REST + SSE route handlers
│   │   ├── db/               # Schema, seed data, connection, and init logic
│   │   ├── llm/              # LLM client, prompt, orchestrator, mock mode
│   │   ├── market/           # Market data: simulator, Massive client, cache, service
│   │   ├── models/           # Pydantic request/response models
│   │   └── services/         # Trade/portfolio/watchlist business logic
│   ├── tests/                # pytest suite (mirrors app/ structure)
│   └── static/               # Frontend build output, copied in at Docker build time; served by FastAPI (not in repo)
├── planning/                 # Project-wide documentation for agents
│   ├── PLAN.md               # This document
│   └── ...                   # Additional agent reference docs
├── scripts/
│   ├── start_mac.sh          # Launch Docker container (macOS/Linux)
│   ├── stop_mac.sh           # Stop Docker container (macOS/Linux)
│   ├── start_windows.ps1     # Launch Docker container (Windows PowerShell)
│   └── stop_windows.ps1      # Stop Docker container (Windows PowerShell)
├── test/                     # Playwright E2E tests + docker-compose.test.yml
├── db/                       # Bind mount target (SQLite file lives here at runtime)
│   └── .gitkeep              # Directory exists in repo; finally.db is gitignored
├── Dockerfile                # Multi-stage build (Node → Python)
├── docker-compose.yml        # Optional convenience wrapper
├── .env                      # Environment variables (gitignored)
├── .env.example              # Documents all runtime env vars (committed)
└── .gitignore
```

### Key Boundaries

- **`frontend/`** is a self-contained Next.js project. It knows nothing about Python. It talks to the backend via `/api/*` endpoints and `/api/stream/*` SSE endpoints. Internal structure is up to the Frontend Engineer agent.
- **`backend/`** is a self-contained uv project with its own `pyproject.toml`. It owns all server logic including database initialization, schema, seed data, API routes, SSE streaming, market data, and LLM integration. Internal structure is up to the Backend/Market Data agents.
- **`backend/app/db/`** contains schema definitions and seed logic. The backend initializes the database idempotently on startup, stores one explicit schema-version value, and fails clearly if the database is incompatible or corrupt.
- **`db/`** at the top level is the runtime bind-mount point. The SQLite file (`db/finally.db`) is created here by the backend and persists across container restarts via the Docker bind mount.
- **`planning/`** contains project-wide documentation, including this plan. All agents reference files here as the shared contract.
- **`test/`** contains Playwright E2E tests and supporting infrastructure (e.g., `docker-compose.test.yml`). Unit tests live within `frontend/` and `backend/` respectively, following each framework's conventions.
- **`scripts/`** contains start/stop scripts that wrap Docker commands.

---

## 5. Environment Variables

```bash
# Optional: OpenRouter API key for real LLM chat functionality
# If not set, real chat is disabled; mock mode remains available
OPENROUTER_API_KEY=

# Optional: Massive (Polygon.io) API key for real market data
# If not set, the built-in market simulator is used (recommended for most users)
MASSIVE_API_KEY=

# Optional: Massive polling interval in milliseconds (ignored when using the simulator)
# Default matches the free tier (5 calls/min); lower it if using a paid tier
MASSIVE_POLL_INTERVAL_MS=15000

# Optional: Set to "true" for deterministic mock LLM responses (testing)
LLM_MOCK=false

# Optional runtime tuning
MARKET_DATA_INTERVAL_MS=500
MARKET_DATA_TIMEOUT_MS=5000
LLM_TIMEOUT_MS=10000

# Optional: price staleness threshold in milliseconds
# Must exceed the active polling interval for the selected data source
# (MARKET_DATA_INTERVAL_MS for the simulator, MASSIVE_POLL_INTERVAL_MS for Massive)
# Defaults to 2x the active polling interval unless explicitly set
PRICE_STALE_AFTER_MS=
```

### Behavior

- If `MASSIVE_API_KEY` is set and non-empty → backend uses Massive REST API for market data
- If `MASSIVE_API_KEY` is absent or empty → backend uses the built-in market simulator
- If `OPENROUTER_API_KEY` is absent or empty → backend starts normally and reports real chat as disabled with a clear status; mock mode still works without credentials
- If `LLM_MOCK=true` → backend returns deterministic mock LLM responses (for E2E tests)
- `MASSIVE_POLL_INTERVAL_MS` controls Massive polling cadence; ignored when using the simulator, which polls at `MARKET_DATA_INTERVAL_MS`
- `PRICE_STALE_AFTER_MS` defaults to 2x the active polling interval (simulator or Massive) unless explicitly overridden, so normal polling cadence never blocks trading
- `LLM_TIMEOUT_MS` bounds the LLM call; on timeout the chat request fails cleanly with a clear error (see LLM Integration)
- Runtime intervals, timeouts, and stale-price thresholds are configurable
- The backend reads `.env` from the project root (mounted into the container or read via docker `--env-file`)
- `.env.example` documents all runtime values; logs must never expose secrets

---

## 6. Market Data

### Two Implementations, One Interface

Both the simulator and the Massive client implement the same abstract interface. The backend selects which to use based on the environment variable. All downstream code (SSE streaming, price cache, frontend) is agnostic to the source.

### Simulator (Default)

- Generates prices using geometric Brownian motion (GBM) with hardcoded per-ticker drift and volatility constants
- Updates at ~500ms intervals
- Correlated moves across tickers (e.g., tech stocks move together)
- Occasional random "events" — sudden 2-5% moves on a ticker for drama
- Starts from realistic seed prices (e.g., AAPL ~$190, GOOGL ~$175, etc.)
- Uses a fixed random seed in tests for deterministic output
- Runs as an in-process background task — no external dependencies

### Massive API (Optional)

- REST API polling (not WebSocket) — simpler, works on all tiers
- Polls all ten supported tickers on the configurable `MASSIVE_POLL_INTERVAL_MS` interval, regardless of watchlist membership — the watchlist is a UI preference only and does not control polling
- Free tier (5 calls/min): default `MASSIVE_POLL_INTERVAL_MS=15000` (15 seconds)
- Paid tiers: lower `MASSIVE_POLL_INTERVAL_MS` to 2-15 seconds depending on tier
- Parses REST response into the same format as the simulator

### Shared Price Cache

- A single background task (simulator or Massive poller) writes to an in-memory price cache
- The cache holds the latest price, previous price, UTC ISO-8601 timestamp, and freshness state for each ticker
- Trading is ready only when all supported tickers have fresh cached prices; expired entries are marked stale
- The staleness threshold (`PRICE_STALE_AFTER_MS`) is set relative to the active data source's polling interval, so normal polling cadence never marks fresh prices as stale
- SSE streams read from this cache and push updates to connected clients
- Startup and clean shutdown explicitly manage the market-data task

### SSE Streaming

- Endpoint: `GET /api/stream/prices`
- Long-lived SSE connection; client uses native `EventSource` API
- Server sends a full initial price snapshot, then batched updates only for prices that actually change (prevents spurious flash animations)
- Each price entry contains ticker, price, previous price, UTC ISO-8601 timestamp, and change direction
- Server sends heartbeats to keep idle connections alive
- Client handles reconnection automatically (EventSource has built-in retry); every reconnect receives a fresh full snapshot
- The MVP does not replay missed events, use `Last-Event-ID`, or implement complex backpressure

Example events:

```
event: snapshot
data: {"prices": [{"ticker": "AAPL", "price": 191.23, "previous_price": 191.23, "timestamp": "2026-07-05T14:32:10Z", "direction": "flat"}, ...]}

event: price_update
data: {"prices": [{"ticker": "AAPL", "price": 191.55, "previous_price": 191.23, "timestamp": "2026-07-05T14:32:11Z", "direction": "up"}]}

: heartbeat
```

`snapshot` is sent once per connection (initial and every reconnect) with all ten tickers. `price_update` carries only tickers whose price changed since the last message. A heartbeat comment is sent every 15 seconds to keep idle connections alive.

---

## 7. Database

### SQLite Initialization on Startup

The backend initializes the SQLite database idempotently during application startup. If the file doesn't exist or is empty, it creates the schema and seeds default data. It enables foreign-key enforcement, uses WAL (write-ahead logging) journal mode, records one explicit schema-version value, and fails clearly on an incompatible, partial, or corrupt database. This means:

- No separate migration step
- No manual database setup
- Fresh `db/` bind mounts start with a clean, seeded database automatically

### Concurrency and Write Safety

All request-path database access uses `aiosqlite`, so blocking I/O never runs directly on the event loop that also serves SSE price streaming. Alongside WAL mode, the backend sets a `busy_timeout` PRAGMA and serializes writes with an application-level lock, so concurrent writers (manual trades, LLM-triggered trades, watchlist changes, and the periodic snapshot task) queue briefly instead of failing with `SQLITE_BUSY`.

### Schema

Owned tables include a `user_id` column defaulting to `"default"` and referencing `users_profile.id`. This is hardcoded for now (single-user) but keeps ownership explicit.

**users_profile** — User state (cash balance)
- `id` TEXT PRIMARY KEY (default: `"default"`)
- `cash_balance` REAL (default: `10000.0`, nonnegative)
- `created_at` TEXT (ISO timestamp)

**watchlist** — Tickers the user is watching
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `added_at` TEXT (ISO timestamp)
- UNIQUE constraint on `(user_id, ticker)`

**positions** — Current holdings (one row per ticker per user). A sell that reduces quantity to exactly zero deletes the row rather than keeping a zero-quantity position. A buy recomputes `avg_cost` as the weighted average of the existing position value and the new purchase: `avg_cost' = (quantity * avg_cost + buy_quantity * price) / (quantity + buy_quantity)`.
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `quantity` REAL (fractional shares supported)
- `avg_cost` REAL
- `updated_at` TEXT (ISO timestamp)
- UNIQUE constraint on `(user_id, ticker)`
- CHECK constraint requiring nonnegative quantity

**trades** — Trade history (append-only log). Left unbounded for the MVP — acceptable retention for a local, single-user portfolio project.
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `ticker` TEXT
- `side` TEXT (`"buy"` or `"sell"`)
- `quantity` REAL (fractional shares supported)
- `price` REAL
- `executed_at` TEXT (ISO timestamp)
- CHECK constraints requiring side to be `"buy"` or `"sell"` and quantity to be positive

**portfolio_snapshots** — Portfolio value over time (for P&L chart). Recorded once per minute while the application runs and immediately after each trade execution; on startup, an additional snapshot is recorded unless the database was just seeded (avoiding a near-duplicate of the initial seed snapshot). Only the most recent 1000 snapshots per user are retained; older rows are pruned. This is a demo retention policy (~16.7 hours of history at one-minute resolution) with no down-sampling.
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `total_value` REAL
- `recorded_at` TEXT (ISO timestamp)

**chat_messages** — Conversation history with LLM. Left unbounded for the MVP — acceptable retention for a local, single-user portfolio project.
- `id` TEXT PRIMARY KEY (UUID)
- `user_id` TEXT (default: `"default"`)
- `role` TEXT (`"user"` or `"assistant"`)
- `content` TEXT
- `actions` TEXT (JSON — trades executed, watchlist changes made; null for user messages)
- `created_at` TEXT (ISO timestamp)

### Numeric Precision

Monetary calculations (cash, prices, average cost, P&L) are performed in the backend using Python's `Decimal` type, then rounded to two decimal places before being stored or returned. SQLite columns remain `REAL` for the MVP; the `Decimal`-based rounding at the service layer keeps values consistent despite floating-point storage.

### Default Seed Data

- One user profile: `id="default"`, `cash_balance=10000.0`
- Ten watchlist entries: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX
- One initial portfolio snapshot with `total_value=10000.0`

### Snapshot Recording

A background task records a portfolio snapshot once per minute while the application runs, in addition to a snapshot taken on startup (skipped if the database was just seeded, to avoid a near-duplicate of the initial seed snapshot) and the snapshot taken immediately after each trade. This lets the P&L chart reflect portfolio value over time — including market movement between trades — and persist across application restarts. Retention is capped at the most recent 1000 snapshots per user to keep the table bounded; this is a deliberate demo-scale retention policy, not a production archival strategy. Startup and clean shutdown explicitly manage this background task, the same way the market-data task is managed.

---

## 8. API Endpoints

All endpoints use explicit Pydantic request and response models with documented limits and examples. Errors use a common stable envelope and documented status codes. Collections have deterministic ordering. Symbols are trimmed and canonicalized to uppercase; only AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, and NFLX are supported. Watchlist entries may report a pending or unavailable price, but trades require a fresh cached price.

### Error Envelope

All error responses share one JSON shape:

```json
{
  "error": {
    "code": "INSUFFICIENT_CASH",
    "message": "Not enough cash to complete this trade"
  }
}
```

Stable error codes: `VALIDATION_ERROR`, `UNSUPPORTED_SYMBOL`, `PRICE_UNAVAILABLE`, `INSUFFICIENT_CASH`, `INSUFFICIENT_SHARES`, `LLM_UNAVAILABLE`. Validation errors (`VALIDATION_ERROR`, `UNSUPPORTED_SYMBOL`) return `422`; domain errors (`PRICE_UNAVAILABLE`, `INSUFFICIENT_CASH`, `INSUFFICIENT_SHARES`, `LLM_UNAVAILABLE`) return `409`. There is no dedicated "ticker not found" case: unsupported symbols always resolve to `UNSUPPORTED_SYMBOL`, and watchlist add/remove are idempotent rather than erroring on a missing ticker.

### Success Status Codes

`GET` endpoints return `200`. `POST /api/portfolio/trade` and `POST /api/chat` return `200`. `POST /api/watchlist` returns `201` when a new ticker is added, or `200` when it already exists. `DELETE /api/watchlist/{ticker}` returns `204` in all cases.

### Market Data
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stream/prices` | SSE stream of live price updates |

### Portfolio
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/portfolio` | Current positions, cash balance, total value, unrealized P&L |
| POST | `/api/portfolio/trade` | Execute a trade: `{ticker, quantity, side}` |
| GET | `/api/portfolio/history` | Portfolio value snapshots over time (for P&L chart) |

Trade execution uses one authoritative backend service for both manual and LLM actions. A single serialized SQLite transaction validates normalized input, captures one fresh price, updates cash and positions, inserts the trade, and records the post-trade snapshot. Money is rounded to cents, and failures return stable error codes without partial writes. Portfolio responses capture one coherent price snapshot; after a successful trade, the frontend refetches the portfolio. The complete, small portfolio history is returned without pagination. `GET /api/portfolio` is the authoritative baseline (cash balance, positions with quantity and average cost); between refetches, the frontend derives live total value and unrealized P&L from that baseline plus streamed prices. Idempotency keys are out of scope for the MVP — the backend transaction prevents partial writes, and the frontend disables Buy/Sell controls while a request is in flight to avoid duplicate submissions.

Example `GET /api/portfolio` response:

```json
{
  "cash_balance": 8450.00,
  "positions": [
    {"ticker": "AAPL", "quantity": 10, "avg_cost": 185.20, "current_price": 191.23, "unrealized_pnl": 60.30, "pct_change": 3.26}
  ],
  "total_value": 10362.30
}
```

Example `POST /api/portfolio/trade` request/response:

```json
// request
{"ticker": "AAPL", "quantity": 5, "side": "buy"}

// response
{"ticker": "AAPL", "side": "buy", "quantity": 5, "price": 191.23, "executed_at": "2026-07-05T14:32:10Z", "cash_balance": 7493.85, "total_value": 10362.30}
```

Example `GET /api/portfolio/history` response:

```json
{"snapshots": [{"total_value": 10000.00, "recorded_at": "2026-07-05T09:00:00Z"}, {"total_value": 10125.40, "recorded_at": "2026-07-05T09:01:00Z"}]}
```

### Watchlist
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/watchlist` | Current watchlist tickers with latest prices |
| POST | `/api/watchlist` | Add a ticker: `{ticker}` |
| DELETE | `/api/watchlist/{ticker}` | Remove a ticker |

Example `GET /api/watchlist` response:

```json
{"tickers": [
  {"ticker": "AAPL", "price": 191.23, "price_status": "available", "added_at": "2026-07-05T09:00:00Z"},
  {"ticker": "TSLA", "price": null, "price_status": "pending", "added_at": "2026-07-05T09:05:00Z"}
]}
```

`price_status` is one of `"pending"` (no price cached yet), `"available"` (fresh), `"stale"` (cached but past the freshness threshold), or `"unavailable"` (data source error). `price` is `null` whenever `price_status` is `"pending"` or `"unavailable"`.

`POST /api/watchlist` takes `{"ticker": "AAPL"}` and returns the ticker entry; adding a ticker already on the watchlist is idempotent and returns the existing entry. `DELETE /api/watchlist/{ticker}` returns `204`, including when the ticker was not on the watchlist.

### Chat
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/chat` | Load recent chat history (last 100 messages, oldest first) for display on page load |
| POST | `/api/chat` | Send a message, receive complete JSON response (message + executed actions) |

Example `POST /api/chat` request/response:

```json
// request
{"message": "Buy 5 shares of AAPL"}

// response
{
  "message": "Bought 5 shares of AAPL at $191.23.",
  "actions": [
    {"type": "trade", "status": "success", "ticker": "AAPL", "side": "buy", "quantity": 5, "price": 191.23}
  ]
}
```

Example with a watchlist change and a failed trade:

```json
{
  "message": "Added TSLA to your watchlist. I couldn't sell 5 AAPL — you only hold 2 shares.",
  "actions": [
    {"type": "watchlist_change", "status": "success", "ticker": "TSLA", "action": "add"},
    {"type": "trade", "status": "failed", "ticker": "AAPL", "side": "sell", "quantity": 5, "code": "INSUFFICIENT_SHARES", "message": "Not enough shares to complete this trade"}
  ]
}
```

Each action entry reports `"status": "success"` or `"status": "failed"`; failed entries include an error `code` and `message` from the error envelope, alongside any successful actions in the same array.

### System
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health and market-data readiness check (for Docker/deployment) |

Example `GET /api/health` response:

```json
{"status": "ok", "market_data": "ready", "llm": "enabled"}
```

`market_data` is `"ready"` once all ten tickers have a fresh cached price, otherwise `"starting"`. `llm` is `"enabled"`, `"disabled"` (no `OPENROUTER_API_KEY`), or `"mock"` (`LLM_MOCK=true`).

---

## 9. LLM Integration

When writing code to make calls to LLMs, use cerebras-inference skill to use LiteLLM via OpenRouter to the `openrouter/openai/gpt-oss-120b` model with Cerebras as the inference provider. Structured Outputs should be used to interpret the results.

An OPENROUTER_API_KEY may be provided via `.env`.

### How It Works

When the user sends a chat message, the backend:

1. Loads the user's current portfolio context (cash, positions with P&L, watchlist with live prices, total portfolio value)
2. Loads the last 20 messages of conversation history from the `chat_messages` table
3. Stores the user's new message and constructs a prompt with a system message, portfolio context, conversation history, and that message
4. Calls the LLM once via LiteLLM → OpenRouter, requesting structured output, using the cerebras-inference skill
5. Treats the model output as untrusted and parses it into bounded actions
6. Executes each trade or watchlist change through the same authoritative backend services used by manual requests
7. Stores the assistant message and per-action results in `chat_messages`
8. Returns assistant prose and each authoritative action result separately to the frontend (no token-by-token streaming and no second model call)

If the LLM call fails or exceeds `LLM_TIMEOUT_MS`, the backend returns a clear error response to the frontend and executes no actions; the user's message is still stored, but no assistant message is recorded for that failed attempt. There is no advanced recovery or pending-state workflow for the MVP.

### Structured Output Schema

The LLM is instructed to respond with JSON matching this schema:

```json
{
  "message": "Your conversational response to the user",
  "trades": [
    {"ticker": "AAPL", "side": "buy", "quantity": 10}
  ],
  "watchlist_changes": [
    {"ticker": "AAPL", "action": "remove"}
  ]
}
```

- `message` (required): The conversational text shown to the user
- `trades` (optional): Array of trades to auto-execute. Each trade goes through the same validation as manual trades (sufficient cash for buys, sufficient shares for sells)
- `watchlist_changes` (optional): Array of watchlist modifications. Each entry has `ticker` (string) and `action` (`"add"` or `"remove"`)

### Auto-Execution

Trades specified by the LLM execute automatically — no confirmation dialog — but only when the user has explicitly requested execution, per the system prompt guidance above. This is a deliberate design choice:
- It's a simulated environment with fake money, so the stakes are zero
- It creates an impressive, fluid demo experience
- It demonstrates agentic AI capabilities — the core theme of the course

Backend validation is always authoritative regardless of what the model returns. If an action fails validation (e.g., insufficient cash), its authoritative result is rendered separately from the assistant prose.

### System Prompt Guidance

The LLM should be prompted as "FinAlly, an AI trading assistant" with instructions to:
- Analyze portfolio composition, risk concentration, and P&L
- Suggest trades with reasoning
- Only include a trade in `trades` when the user has explicitly requested execution (e.g., "buy X", "sell Y", "yes, do it") — analysis, explanations, and recommendations must never themselves trigger a trade
- Manage the watchlist proactively
- Be concise and data-driven in responses
- Always respond with valid structured JSON

### LLM Mock Mode

When `LLM_MOCK=true`, the backend returns deterministic mock responses instead of calling OpenRouter. This enables:
- Fast, free, reproducible E2E tests
- Development without an API key
- CI/CD pipelines

---

## 10. Frontend Design

### Layout

The frontend is a single-page application with a dense, terminal-inspired layout. The specific component architecture and layout system is up to the Frontend Engineer, but the UI should include these elements:

- **Watchlist panel** — grid/table of watched tickers with: ticker symbol, current price (flashing green/red on change), change since session start %, and a sparkline mini-chart (accumulated from SSE since page load). Change since session start is computed client-side against the reference price captured from the first SSE update received for that ticker this session, so it works identically regardless of market-data source.
- **Main chart area** — larger chart for the currently selected ticker, populated exclusively from the live SSE stream after page load (starts empty and fills in progressively). Clicking a ticker in the watchlist selects it here.
- **Portfolio heatmap** — treemap visualization where each rectangle is a position, sized by portfolio weight, colored by P&L (green = profit, red = loss)
- **P&L chart** — line chart showing total portfolio value over time, using data from `portfolio_snapshots`
- **Positions table** — tabular view of all positions: ticker, quantity, avg cost, current price, unrealized P&L, % change
- **Trade bar** — simple input area: ticker field, quantity field, buy button, sell button. Market orders, instant fill. Buy/sell buttons are disabled while a trade request is in flight, to prevent duplicate submissions.
- **AI chat panel** — docked/collapsible sidebar. Message input, scrolling conversation history, loading indicator while waiting for LLM response. The message input is disabled while a response is pending, to prevent duplicate submissions. Trade executions and watchlist changes shown inline as confirmations.
- **Header** — portfolio total value (updating live), connection status indicator, cash balance

### Technical Notes

- Use `EventSource` for SSE connection to `/api/stream/prices`
- Performant charting library preferred (Lightweight Charts or Recharts) for the streaming charts and sparklines
- Price flash effect: on receiving a new price, briefly apply a CSS class with background color transition, then remove it
- Apply SSE price updates client-side between trades: recalculate unrealized P&L and total portfolio value from the latest `GET /api/portfolio` baseline (positions with quantity and avg_cost, cash balance) plus live streamed prices; refetch the portfolio after a completed trade to get the new baseline
- All API calls go to the same origin (`/api/*`) — no CORS configuration needed
- Tailwind CSS for styling with a custom dark theme

---

## 11. Docker & Deployment

### Multi-Stage Dockerfile

```
Stage 1: Node 20 slim
  - Copy frontend/
  - npm ci && npm run build (installs from the committed lockfile, produces static export)

Stage 2: Python 3.12 slim
  - Install uv
  - Copy backend/
  - uv sync (install Python dependencies from lockfile)
  - Copy frontend build output into a static/ directory
  - Expose port 8000
  - CMD: uvicorn serving FastAPI app
```

FastAPI serves the static frontend files and all API routes on port 8000.

`/api/*` routes take precedence over static files. FastAPI serves one root page from the documented Next.js export directory; client-side routes and SPA fallback are not supported.

### Database Persistence (Bind Mount)

The SQLite database persists via a bind mount of the project's `db/` directory:

```bash
docker run -v ./db:/app/db -p 8000:8000 --env-file .env finally
```

The `db/` directory in the project root maps directly to `/app/db` in the container. The backend writes `finally.db` to this path. Bind mounts inherit the host directory's ownership, so the container's user must be able to write to it — for local Docker runs, ensure `./db` is writable by the container (e.g., `start_mac.sh`/`start_windows.ps1` create the directory and adjust its permissions if it doesn't already exist).

### Start/Stop Scripts

**`scripts/start_mac.sh`** (macOS/Linux):
- Builds the Docker image if not already built (or if `--build` flag passed)
- Creates `db/` if missing and ensures it is writable by the container
- Runs the container with the bind mount, port mapping, and `.env` file
- Prints the URL to access the app
- May optionally open the browser as a host-only convenience

**`scripts/stop_mac.sh`** (macOS/Linux):
- Stops and removes the running container
- Does NOT remove the `db/` directory (data persists)

**`scripts/start_windows.ps1`** / **`scripts/stop_windows.ps1`**: PowerShell equivalents for Windows.

All scripts should be idempotent — safe to run multiple times.

### Optional Cloud Deployment

The container is designed to deploy to AWS App Runner, Render, or any container platform. A Terraform configuration for App Runner may be provided in a `deploy/` directory as a stretch goal, but is not part of the core build.

---

## 12. Testing Strategy

### Unit Tests (within `frontend/` and `backend/`)

**Backend (pytest)**:
- Market data: simulator generates deterministic valid prices with a fixed seed, GBM math is correct, Massive API response parsing works, both implementations conform to the abstract interface
- Portfolio: successful trades, P&L calculations, insufficient cash, insufficient shares, unsupported symbols, and full transaction rollback
- Database: idempotent initialization, seed data, schema-version checks, and clear failure for incompatible or corrupt databases
- LLM: structured output parsing handles all valid schemas, graceful handling of malformed responses, and deterministic mock actions executed through authoritative services
- API routes: correct status codes, response shapes, error handling
- SSE: reconnect receives a fresh snapshot and disconnect cleanup leaves no background task leak

**Frontend (React Testing Library + Jest)**:
- Component rendering with mock data
- Price flash animation triggers correctly on price changes
- Watchlist CRUD operations
- Portfolio display calculations
- Chat message rendering and loading state

### E2E Tests (in `test/`)

**Infrastructure**: A separate `docker-compose.test.yml` in `test/` that spins up the app container plus a Playwright container. This keeps browser dependencies out of the production image.

**Environment**: Tests run with `LLM_MOCK=true` by default for speed and determinism. Fixtures include fixed gain/loss data for chart colors and a documented mock-chat input-to-action mapping.

**Key Scenarios**:
- Fresh start: default watchlist appears, $10k balance shown, prices are streaming
- Add and remove a ticker from the watchlist
- Buy shares: cash decreases, position appears, portfolio updates
- Sell shares: cash increases, position updates or disappears
- Portfolio visualization: heatmap renders with correct colors, P&L chart has data points
- AI chat (mocked): send a message, receive a response, trade execution appears inline
- SSE resilience: disconnect and verify reconnection
