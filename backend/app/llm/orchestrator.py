from __future__ import annotations

import json
import os
from decimal import Decimal

from ..db import get_recent_messages, insert_message
from ..errors import ApiError, LlmUnavailable
from ..services import (
    AppState,
    execute_trade,
    get_portfolio,
    watchlist_add,
    watchlist_remove,
    watchlist_get,
)
from .client import call_model
from .mock import mock_output
from .prompt import build_context, build_messages
from .responses import ChatActionResult, ChatResponse
from .schema import LlmOutput, LlmTrade, LlmWatchlistChange

HISTORY_LIMIT = 20


def llm_status() -> str:
    """Report the active chat mode for /api/health and app.state.llm_status."""
    if os.environ.get("LLM_MOCK", "").lower() == "true":
        return "mock"
    if os.environ.get("OPENROUTER_API_KEY"):
        return "enabled"
    return "disabled"


def _fmt_qty(qty: float) -> str:
    return f"{qty:g}"


async def _run_trade(state: AppState, trade: LlmTrade) -> ChatActionResult:
    try:
        result = await execute_trade(
            state, trade.ticker, trade.side, Decimal(str(trade.quantity))
        )
    except ApiError as exc:
        verb = "buy" if trade.side == "buy" else "sell"
        return ChatActionResult(
            type="trade",
            status="failed",
            ticker=trade.ticker.strip().upper(),
            side=trade.side,
            quantity=trade.quantity,
            code=exc.code,
            message=f"Could not {verb} {_fmt_qty(trade.quantity)} "
            f"{trade.ticker.strip().upper()}: {exc.message}",
        )
    verb = "Bought" if result.side == "buy" else "Sold"
    return ChatActionResult(
        type="trade",
        status="success",
        ticker=result.ticker,
        side=result.side,
        quantity=result.quantity,
        price=result.price,
        message=f"{verb} {_fmt_qty(result.quantity)} {result.ticker} "
        f"at ${result.price:,.2f}.",
    )


async def _run_watchlist_change(
    state: AppState, change: LlmWatchlistChange
) -> ChatActionResult:
    ticker = change.ticker.strip().upper()
    try:
        if change.action == "add":
            entry, created = await watchlist_add(state, change.ticker)
            message = (
                f"Added {entry.ticker} to your watchlist."
                if created
                else f"{entry.ticker} is already on your watchlist."
            )
            ticker = entry.ticker
        else:
            await watchlist_remove(state, change.ticker)
            message = f"Removed {ticker} from your watchlist."
    except ApiError as exc:
        return ChatActionResult(
            type="watchlist_change",
            status="failed",
            ticker=ticker,
            action=change.action,
            code=exc.code,
            message=exc.message,
        )
    return ChatActionResult(
        type="watchlist_change",
        status="success",
        ticker=ticker,
        action=change.action,
        message=message,
    )


async def _generate(state: AppState, user_message: str) -> LlmOutput:
    """Produce structured output from the mock or the real model. Raises
    LlmUnavailable when chat is disabled or the model call fails."""
    mode = llm_status()
    if mode == "mock":
        return mock_output(user_message)
    if mode == "disabled":
        raise LlmUnavailable("Chat is disabled: no OPENROUTER_API_KEY configured")
    portfolio = await get_portfolio(state)
    watchlist = await watchlist_get(state)
    context = build_context(portfolio, watchlist)
    history = await get_recent_messages(state.db, HISTORY_LIMIT)
    messages = build_messages(context, history)
    try:
        return await call_model(messages)
    except Exception as exc:
        raise LlmUnavailable("The AI assistant is currently unavailable") from exc


async def handle_chat(state: AppState, user_message: str) -> ChatResponse:
    """Store the user message, call the model (or mock), execute the proposed
    actions through the authoritative services, store the assistant message,
    and return prose plus per-action authoritative results.

    On any model failure or timeout the user message is stored, nothing is
    executed, and LlmUnavailable propagates (no assistant message recorded).
    """
    async with state.db.transaction():
        await insert_message(state.db, "user", user_message, None)

    output = await _generate(state, user_message)

    results: list[ChatActionResult] = []
    for trade in output.trades:
        results.append(await _run_trade(state, trade))
    for change in output.watchlist_changes:
        results.append(await _run_watchlist_change(state, change))

    actions_json = (
        json.dumps([r.model_dump(exclude_none=True) for r in results])
        if results
        else None
    )
    async with state.db.transaction():
        await insert_message(state.db, "assistant", output.message, actions_json)

    return ChatResponse(message=output.message, actions=results)
