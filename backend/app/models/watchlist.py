from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PriceStatus = Literal["pending", "available", "stale", "unavailable"]


class WatchlistAddRequest(BaseModel):
    ticker: str = Field(examples=["AAPL"])


class WatchlistEntry(BaseModel):
    ticker: str
    price: float | None = Field(examples=[191.23])
    price_status: PriceStatus
    added_at: str


class WatchlistResponse(BaseModel):
    tickers: list[WatchlistEntry]
