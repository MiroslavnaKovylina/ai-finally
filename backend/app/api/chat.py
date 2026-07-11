from __future__ import annotations

import json
from typing import cast

from fastapi import APIRouter, Request

from ..db import get_recent_messages
from ..llm import (
    ChatActionResult,
    ChatHistoryResponse,
    ChatMessageOut,
    ChatRequest,
    ChatResponse,
    handle_chat,
)
from ..services import AppState

router = APIRouter()

HISTORY_LIMIT = 100


def _state(request: Request) -> AppState:
    return cast(AppState, request.app.state)


def _parse_actions(raw: str | None) -> list[ChatActionResult] | None:
    if raw is None:
        return None
    return [ChatActionResult.model_validate(item) for item in json.loads(raw)]


@router.get(
    "/api/chat",
    response_model=ChatHistoryResponse,
    response_model_exclude_none=True,
)
async def read_chat(request: Request) -> ChatHistoryResponse:
    messages = await get_recent_messages(_state(request).db, HISTORY_LIMIT)
    return ChatHistoryResponse(
        messages=[
            ChatMessageOut(
                role=m.role,
                content=m.content,
                actions=_parse_actions(m.actions),
                created_at=m.created_at,
            )
            for m in messages
        ]
    )


@router.post(
    "/api/chat",
    response_model=ChatResponse,
    response_model_exclude_none=True,
)
async def post_chat(request: Request, body: ChatRequest) -> ChatResponse:
    return await handle_chat(_state(request), body.message)
