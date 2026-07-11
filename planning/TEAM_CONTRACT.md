# FinAlly Team Contract

This is the coordination contract for the agent team building FinAlly. `planning/PLAN.md`
is the product/spec source of truth. This file defines **who owns which files**, the
**internal Python interfaces** between backend layers, and the **build phases**, so agents
work in parallel without colliding.

## Authoritative facts

- The **market-data backend is DONE**. Its real interface is described in
  `planning/MARKET_DATA_SUMMARY.md` and lives in `backend/app/market/`.
- `backend/CLAUDE.md` is **STALE / WRONG** (it describes `PriceUpdate`,
  `create_market_data_source`, `create_stream_router`, `seed_prices.py` — none of which
  exist). Ignore it. The DevOps/lead will fix it. Trust `app/market/__init__.py` exports.
- Python: `uv` only (`uv run`, `uv add`), Python >=3.11, `mypy --strict`, `ruff`. Money uses
  `Decimal`, rounded to 2dp at the service layer. No emojis in code/logs.

## Market-data interface you consume (already built)

From `app.market`:
- `SUPPORTED_SYMBOLS: tuple[str,...]`, `normalize_symbols(seq) -> list[str]`,
  `UnsupportedSymbolError`.
- `PriceCache` (instance at `app.state.price_cache`):
  - `.fresh_price(symbol) -> CachedPrice` — raises `PriceUnavailableError(symbol, status)`
    if not fresh. **Use this for trades.**
  - `.status(symbol) -> "pending"|"available"|"stale"` and `.get(symbol) -> CachedPrice|None`
    (may be `"unavailable"` conceptually via None) — use for watchlist price_status.
  - `.snapshot() -> list[CachedPrice]`, `.all_fresh() -> bool`.
  - `CachedPrice` fields: `symbol`, `price: Decimal`, `previous_price: Decimal`, `as_of`,
    `received_at`, `source`, `recency`, `.direction`.

## Directory & file ownership (do NOT edit files you don't own)

| Owner | Owns |
|---|---|
| Data Engineer | `backend/app/db/` (new pkg: connection, schema, init/seed, repositories, snapshot task) |
| Backend API Engineer | `backend/app/services/` (portfolio, trade, watchlist), `backend/app/api/portfolio.py`, `backend/app/api/watchlist.py`, `backend/app/models/` (pydantic schemas), `backend/app/errors.py` (error envelope) |
| LLM Engineer | `backend/app/llm/` (client, prompt, schema, mock, orchestrator), `backend/app/api/chat.py` |
| Frontend Engineer | `frontend/` (entire Next.js project) |
| DevOps Engineer | `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `docker-compose` test wiring lives with Integration, `scripts/`, `.env.example`, top-level `db/.gitkeep`, `.gitignore`, `backend/CLAUDE.md` fix, root `AGENTS.md` |
| Unit Test Engineer | `backend/tests/db/`, `backend/tests/services/`, `backend/tests/llm/`, `backend/tests/api/`, `frontend/**/*.test.tsx` |
| Integration Test Engineer | `test/` (Playwright E2E + `docker-compose.test.yml`) |

**Shared files — coordinate through the team lead (do not free-edit):**
- `backend/app/main.py` — router registration + lifespan wiring. Backend API Engineer owns
  edits here; others request changes via the lead / a message.
- `backend/pyproject.toml` — add deps with `uv add`. Announce dep additions in your task
  comments to avoid lockfile churn conflicts. Data Engineer adds `aiosqlite`; LLM Engineer
  adds `litellm`; Backend adds `pydantic` (already transitively via fastapi — prefer that).

## Internal backend interfaces (contract between layers)

### DB layer (Data Engineer provides; API + LLM consume)
Expose an async repository/service API from `app.db`. Target shape (adjust names but keep
semantics; document final signatures in your task comment):

```python
# connection / lifecycle
async def init_db(db_path: str) -> None            # idempotent schema+seed, WAL, FK, schema_version
def get_db() -> Database                            # app.state.db handle (aiosqlite-backed)

# repositories (all async, all use a serialized write lock for writes)
# profile
async def get_profile(db) -> Profile               # cash_balance
async def set_cash_balance(db, amount: Decimal) -> None
# positions
async def get_positions(db) -> list[Position]      # ticker, quantity, avg_cost
async def upsert_position_buy(db, ticker, qty, price) -> None   # weighted avg_cost
async def reduce_position_sell(db, ticker, qty) -> None         # deletes row at qty==0
# trades
async def insert_trade(db, ticker, side, qty, price, executed_at) -> Trade
# watchlist
async def get_watchlist(db) -> list[WatchItem]     # ticker, added_at (ordered)
async def add_watch(db, ticker) -> tuple[WatchItem, bool]  # (entry, created)
async def remove_watch(db, ticker) -> None         # idempotent
# snapshots
async def insert_snapshot(db, total_value: Decimal) -> None    # prunes to last 1000
async def get_snapshots(db) -> list[Snapshot]      # ordered oldest->newest
# chat
async def get_recent_messages(db, limit: int) -> list[ChatMessage]
async def insert_message(db, role, content, actions_json) -> None
```

The **write lock** (single `asyncio.Lock`) must be shared so the trade transaction, watchlist
writes, snapshot task, and LLM-triggered writes serialize. Provide a
`execute_trade`-style single serialized transaction OR expose a shared lock the Trade service
uses. **Decision: the Trade *service* (Backend API) owns trade orchestration; the DB layer
provides a `transaction()` async context manager + the shared write lock so the trade is one
atomic serialized unit.** Data Engineer: expose `db.write_lock` and `db.transaction()`.

### Trade service (Backend API provides; LLM consumes)
```python
async def execute_trade(app_state, ticker: str, side: Literal["buy","sell"], qty: Decimal)
    -> TradeResult   # raises domain errors -> mapped to error envelope codes
async def get_portfolio(app_state) -> PortfolioResponse
async def watchlist_add(app_state, ticker) / watchlist_remove(app_state, ticker)
```
LLM Engineer calls these same functions for auto-execution (never re-implements trade math).

### LLM orchestrator (LLM Engineer provides; Backend chat route consumes)
```python
async def handle_chat(app_state, user_message: str) -> ChatResponse
# does: store user msg, build context, call model (or mock), parse bounded actions,
# execute via trade/watchlist services, store assistant msg, return prose + action results.
```

## Error envelope (Backend API Engineer owns `app/errors.py`)
Single JSON shape `{"error": {"code","message"}}`. Codes: `VALIDATION_ERROR`,
`UNSUPPORTED_SYMBOL` (422); `PRICE_UNAVAILABLE`, `INSUFFICIENT_CASH`, `INSUFFICIENT_SHARES`,
`LLM_UNAVAILABLE` (409). Provide exception classes + a FastAPI exception handler installed in
`main.py`.

## LLM bounds (from REVIEW.md — must implement)
- Pydantic-constrain structured output: max message length, max trades per response (cap ~10),
  max watchlist_changes, positive quantity bounds. Reject whole output if structural limits
  exceeded.
- Model prose must NOT claim execution outcomes; the backend renders deterministic per-action
  result messages. System prompt: only emit `trades` when user explicitly requests execution.

## Phases (the lead sequences agent launches)
- **Phase 1 (parallel):** Data Engineer (DB layer), Frontend (scaffold+UI), DevOps (docker/scripts/env).
- **Phase 2 (after DB):** Backend API (services+routes), LLM (llm pkg + chat) — LLM's pkg is
  disjoint; chat endpoint wiring waits on trade service.
- **Phase 3:** Unit tests (as components land), Integration E2E (after full stack runs in Docker).

## Definition of done
- `uv run pytest` green (backend), frontend build + unit tests green, `mypy --strict` + `ruff` clean.
- `docker build` + start script brings up app on :8000; `/api/health` ready; E2E scenarios pass
  with `LLM_MOCK=true`.

## Working agreement
- Track work on the shared task board (TaskCreate/TaskUpdate). Set your task in_progress when
  you start, completed only when your slice builds+lints+tests clean. Report blockers to the
  lead via SendMessage. Keep modules short, no defensive over-engineering, latest APIs.
