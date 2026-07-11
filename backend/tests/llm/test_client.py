from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from app.llm import client as client_mod
from app.llm.schema import LlmOutput

MESSAGES = [{"role": "user", "content": "hi"}]


def _response(content: str) -> SimpleNamespace:
    """Minimal stand-in for a LiteLLM completion response object."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


async def test_parses_valid_structured_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake(**_: Any) -> SimpleNamespace:
        return _response(
            '{"message": "ok", "trades": '
            '[{"ticker": "AAPL", "side": "buy", "quantity": 3}]}'
        )

    monkeypatch.setattr(client_mod, "acompletion", fake)
    out = await client_mod.call_model(MESSAGES)
    assert isinstance(out, LlmOutput)
    assert out.trades[0].quantity == 3


async def test_malformed_content_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(**_: Any) -> SimpleNamespace:
        return _response("{not json")

    monkeypatch.setattr(client_mod, "acompletion", fake)
    with pytest.raises(ValidationError):
        await client_mod.call_model(MESSAGES)


async def test_out_of_bounds_content_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trades = ",".join(['{"ticker": "AAPL", "side": "buy", "quantity": 1}'] * 11)

    async def fake(**_: Any) -> SimpleNamespace:
        return _response('{"message": "ok", "trades": [' + trades + "]}")

    monkeypatch.setattr(client_mod, "acompletion", fake)
    with pytest.raises(ValidationError):
        await client_mod.call_model(MESSAGES)


async def test_timeout_is_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    async def slow(**_: Any) -> SimpleNamespace:
        await asyncio.sleep(1)
        return _response('{"message": "ok"}')

    monkeypatch.setattr(client_mod, "acompletion", slow)
    monkeypatch.setenv("LLM_TIMEOUT_MS", "10")
    with pytest.raises(asyncio.TimeoutError):
        await client_mod.call_model(MESSAGES)
