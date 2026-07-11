from __future__ import annotations

from decimal import Decimal

import pytest

from app.db import get_positions, get_profile, get_recent_messages
from app.errors import LlmUnavailable
from app.llm import handle_chat
from app.llm.orchestrator import llm_status

from .conftest import FakeState


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MOCK", "true")


async def test_buy_executes_through_authoritative_service(state: FakeState) -> None:
    response = await handle_chat(state, "buy 5 AAPL")

    assert len(response.actions) == 1
    action = response.actions[0]
    assert action.type == "trade"
    assert action.status == "success"
    assert action.ticker == "AAPL"
    assert action.side == "buy"
    assert action.quantity == 5

    positions = await get_positions(state.db)
    assert any(
        p.ticker == "AAPL" and p.quantity == Decimal("5") for p in positions
    )
    assert (await get_profile(state.db)).cash_balance < Decimal("10000.00")

    messages = await get_recent_messages(state.db, 10)
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[1].actions is not None


async def test_prose_only_stores_null_actions(state: FakeState) -> None:
    response = await handle_chat(state, "how am I doing?")
    assert response.actions == []
    messages = await get_recent_messages(state.db, 10)
    assert messages[-1].role == "assistant"
    assert messages[-1].actions is None


async def test_insufficient_cash_reports_failure_without_position(
    state: FakeState,
) -> None:
    response = await handle_chat(state, "buy 1000 AAPL")
    action = response.actions[0]
    assert action.status == "failed"
    assert action.code == "INSUFFICIENT_CASH"
    assert await get_positions(state.db) == []
    # Assistant message is still recorded after a failed action.
    messages = await get_recent_messages(state.db, 10)
    assert messages[-1].role == "assistant"


async def test_sell_without_shares_reports_failure(state: FakeState) -> None:
    response = await handle_chat(state, "sell 5 AAPL")
    action = response.actions[0]
    assert action.status == "failed"
    assert action.code == "INSUFFICIENT_SHARES"


async def test_watchlist_add_executes(state: FakeState) -> None:
    response = await handle_chat(state, "add NVDA")
    action = response.actions[0]
    assert action.type == "watchlist_change"
    assert action.action == "add"
    assert action.status == "success"


async def test_disabled_mode_raises_and_records_only_user_message(
    state: FakeState, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(LlmUnavailable):
        await handle_chat(state, "buy 5 AAPL")
    messages = await get_recent_messages(state.db, 10)
    assert [m.role for m in messages] == ["user"]


def test_llm_status_reports_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MOCK", "true")
    assert llm_status() == "mock"

    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    assert llm_status() == "enabled"

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert llm_status() == "disabled"
