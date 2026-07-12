# FinAlly — AI Trading Workstation

A visually rich, AI-powered trading workstation: live-streaming market data, a simulated portfolio, and an LLM chat assistant that can analyze positions and execute trades on your behalf. It looks and feels like a modern Bloomberg terminal with an AI copilot.

This is the capstone project for an agentic AI coding course, built by coding agents orchestrated through the documentation in [`planning/`](planning/PLAN.md). The full stack — market data, database, REST + SSE API, LLM chat, and frontend — is implemented.

## Stack

- **Frontend**: Next.js 15 + React 19 (TypeScript), static export, Tailwind CSS, Recharts
- **Backend**: FastAPI (Python 3.11+), managed with `uv`, `aiosqlite`
- **Database**: SQLite, bind-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE); simulator by default, optional Massive (Polygon.io) live data
- **AI**: LiteLLM → OpenRouter (Cerebras inference), structured outputs
- **Deployment**: single Docker container, single port (8000)

## Getting Started (Docker)

```bash
# macOS/Linux
./scripts/start_mac.sh

# Windows PowerShell
./scripts/start_windows.ps1
```

Then open `http://localhost:8000`. No login required — you start with $10,000 in virtual cash and a default watchlist of 10 tickers. Stop with `./scripts/stop_mac.sh` / `./scripts/stop_windows.ps1` (the `db/` directory and its data are left intact).

`.env` is optional: the start scripts pass it only when it exists, so the app launches with no configuration. Copy `.env.example` to `.env` to enable real LLM chat (`OPENROUTER_API_KEY`) or real market data (`MASSIVE_API_KEY`).

Without `OPENROUTER_API_KEY`, live market data still streams from the simulator and the portfolio works fully, but real AI chat is disabled. The start scripts do not enable mock chat; set `LLM_MOCK=true` in `.env` for deterministic mock chat responses (used by the E2E tests).

## Project Layout

```
backend/    FastAPI app (app/api, app/db, app/llm, app/market, app/services) + pytest suite
frontend/   Next.js app (app/, src/components, src/hooks, src/lib) + Jest tests
test/       Playwright E2E specs and docker-compose.test.yml
scripts/    start/stop scripts for macOS/Linux and Windows
planning/   Project specification and agent contracts (PLAN.md is the source of truth)
db/         Bind-mount target; SQLite finally.db is created here at runtime (gitignored)
```

## Local Development

```bash
# Backend
cd backend
uv sync --group dev
uv run uvicorn app.main:app --reload    # http://localhost:8000
uv run pytest                            # unit tests
uv run ruff check app tests              # lint
uv run mypy app                          # type-check (strict)

# Frontend
cd frontend
npm ci
npm run dev                              # http://localhost:3000 (proxy /api to the backend)
npm run build                            # static export to out/
npm test                                 # Jest unit tests

# End-to-end (Playwright, against the Docker image)
cd test
npm ci
npm test
```

## Documentation

Full project specification, architecture, API contracts, and testing strategy live in [`planning/PLAN.md`](planning/PLAN.md).
