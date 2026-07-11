# FinAlly — AI Trading Workstation

A visually stunning AI-powered trading workstation: live-streaming market data, a simulated portfolio, and an LLM chat assistant that can analyze positions and execute trades on your behalf. Looks and feels like a modern Bloomberg terminal with an AI copilot.

This is the capstone project for an agentic AI coding course, built entirely by coding agents orchestrated through the documentation in [`planning/`](planning/PLAN.md).

## Stack

- **Frontend**: Next.js (TypeScript), static export
- **Backend**: FastAPI (Python), managed with `uv`
- **Database**: SQLite, bind-mounted for persistence
- **Real-time data**: Server-Sent Events (SSE)
- **AI**: LiteLLM → OpenRouter (Cerebras inference), structured outputs
- **Deployment**: single Docker container, single port (8000)

## Getting Started

```bash
# macOS/Linux
./scripts/start_mac.sh

# Windows
./scripts/start_windows.ps1
```

Then open `http://localhost:8000`. No login required — you start with $10,000 in virtual cash and a default watchlist of 10 tickers.

`.env` is optional: the start scripts pass it only when it exists, so the app launches with no configuration. Copy `.env.example` to `.env` to enable real LLM chat (`OPENROUTER_API_KEY`) or real market data (`MASSIVE_API_KEY`).

Without `OPENROUTER_API_KEY`, live market data still streams from the simulator and the portfolio works fully, but real AI chat is disabled. The start scripts do not enable mock chat; set `LLM_MOCK=true` in `.env` for deterministic mock chat responses (used by the E2E tests).

## Documentation

Full project specification, architecture, API contracts, and testing strategy live in [`planning/PLAN.md`](planning/PLAN.md).
