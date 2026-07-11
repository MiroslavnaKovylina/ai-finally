from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Enforceable bounds on untrusted model output. If the model exceeds any of
# these, Pydantic validation fails and the orchestrator rejects the whole
# output rather than executing a partial, oversized batch of mutations.
MAX_MESSAGE_LEN = 2000
MAX_TRADES = 10
MAX_WATCHLIST_CHANGES = 10
MAX_QUANTITY = 1_000_000

Side = Literal["buy", "sell"]
WatchlistAction = Literal["add", "remove"]


class LlmTrade(BaseModel):
    """A single trade the model proposes. Bounds are structural only; the
    trade service remains the authoritative validator of cash and shares."""

    ticker: str = Field(min_length=1, max_length=10)
    side: Side
    quantity: float = Field(gt=0, le=MAX_QUANTITY)


class LlmWatchlistChange(BaseModel):
    ticker: str = Field(min_length=1, max_length=10)
    action: WatchlistAction


class LlmOutput(BaseModel):
    """The structured response the model must return. List caps prevent one
    response from requesting an unbounded sequence of mutations."""

    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LEN)
    trades: list[LlmTrade] = Field(default_factory=list, max_length=MAX_TRADES)
    watchlist_changes: list[LlmWatchlistChange] = Field(
        default_factory=list, max_length=MAX_WATCHLIST_CHANGES
    )
