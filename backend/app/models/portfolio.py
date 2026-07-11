from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Side = Literal["buy", "sell"]


class PositionOut(BaseModel):
    ticker: str
    quantity: float
    avg_cost: float
    current_price: float
    unrealized_pnl: float
    pct_change: float


class PortfolioResponse(BaseModel):
    cash_balance: float = Field(examples=[8450.00])
    positions: list[PositionOut]
    total_value: float = Field(examples=[10362.30])


class TradeRequest(BaseModel):
    ticker: str = Field(examples=["AAPL"])
    quantity: Decimal = Field(gt=0, le=1_000_000, examples=[5])
    side: Side = Field(examples=["buy"])


class TradeResponse(BaseModel):
    ticker: str
    side: Side
    quantity: float
    price: float
    executed_at: str
    cash_balance: float
    total_value: float


class SnapshotOut(BaseModel):
    total_value: float
    recorded_at: str


class HistoryResponse(BaseModel):
    snapshots: list[SnapshotOut]
