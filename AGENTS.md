# FinAlly — Agent Guide

This project is built by coding agents. Before making changes, read the shared contract:

- `planning/PLAN.md` — product and technical specification (source of truth).
- `planning/TEAM_CONTRACT.md` — file ownership, internal interfaces, and build phases.
- `planning/MARKET_DATA_SUMMARY.md` — the completed market-data subsystem.

## Constraints

- Python: use `uv` only (`uv run ...`, `uv add ...`); Python >= 3.11; `mypy --strict` and `ruff` must stay clean.
- Money uses `Decimal`, rounded to 2 decimal places at the service layer.
- Keep it simple: no defensive over-engineering, short modules and functions, latest library APIs.
- No emojis in code, logs, or output.
- Do not edit files another agent owns (see the ownership table in `planning/TEAM_CONTRACT.md`).

This file mirrors `CLAUDE.md` so agents that look for either find the same guidance.
