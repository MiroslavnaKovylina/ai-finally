from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Profile:
    """User account state. Single row with id 'default' for the MVP."""

    id: str
    cash_balance: Decimal
    created_at: str


@dataclass(frozen=True, slots=True)
class Position:
    """A holding: one row per ticker. Quantity supports fractional shares."""

    ticker: str
    quantity: Decimal
    avg_cost: Decimal
    updated_at: str


@dataclass(frozen=True, slots=True)
class Trade:
    """An executed trade in the append-only history log."""

    id: str
    ticker: str
    side: str
    quantity: Decimal
    price: Decimal
    executed_at: str


@dataclass(frozen=True, slots=True)
class WatchItem:
    """A ticker on the user's watchlist."""

    ticker: str
    added_at: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A point-in-time total portfolio value for the P&L chart."""

    total_value: Decimal
    recorded_at: str


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """One message in the LLM conversation history."""

    id: str
    role: str
    content: str
    actions: str | None
    created_at: str
