from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .schema import Side, WatchlistAction


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000, examples=["Buy 5 shares of AAPL"])


class ChatActionResult(BaseModel):
    """One authoritative action outcome rendered by the backend after
    execution. ``message`` is a deterministic result string; the model's prose
    never claims outcomes or fill prices (see prompt guidance)."""

    type: Literal["trade", "watchlist_change"]
    status: Literal["success", "failed"]
    ticker: str
    message: str
    # trade fields
    side: Side | None = None
    quantity: float | None = None
    price: float | None = None
    # watchlist fields
    action: WatchlistAction | None = None
    # failure fields
    code: str | None = None


class ChatResponse(BaseModel):
    message: str = Field(examples=["Here is what I found in your portfolio."])
    actions: list[ChatActionResult]


class ChatMessageOut(BaseModel):
    role: str
    content: str
    actions: list[ChatActionResult] | None
    created_at: str


class ChatHistoryResponse(BaseModel):
    messages: list[ChatMessageOut]
