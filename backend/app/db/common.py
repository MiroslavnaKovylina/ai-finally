from __future__ import annotations

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def now_iso() -> str:
    """Current UTC time as an ISO-8601 string."""
    return datetime.now(UTC).isoformat()


def to_money(value: object) -> Decimal:
    """Parse a stored REAL into a Decimal rounded to cents."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def to_qty(value: object) -> Decimal:
    """Parse a stored REAL share quantity into a Decimal (fractional allowed)."""
    return Decimal(str(value))
