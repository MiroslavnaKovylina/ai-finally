from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from ..db import (
    get_position,
    get_positions,
    get_profile,
    insert_snapshot,
    insert_trade,
    reduce_position_sell,
    set_cash_balance,
    upsert_position_buy,
)
from ..errors import (
    InsufficientCash,
    InsufficientShares,
    PriceUnavailable,
    UnsupportedSymbol,
    ValidationError,
)
from ..market import PriceUnavailableError, UnsupportedSymbolError, normalize_symbols
from ..models import Side, TradeResponse
from .context import AppState, current_price, money


def _normalize_ticker(ticker: str) -> str:
    try:
        (symbol,) = normalize_symbols([ticker])
    except UnsupportedSymbolError as exc:
        raise UnsupportedSymbol(f"Symbol {exc.symbol} is not supported") from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return symbol


async def execute_trade(
    state: AppState, ticker: str, side: Side, quantity: Decimal
) -> TradeResponse:
    """Execute a market order as one atomic, serialized transaction.

    Captures a single fresh price, validates cash (buy) or shares (sell),
    updates cash and positions, appends the trade, and records a post-trade
    snapshot. Money is Decimal rounded to cents; no partial writes occur.
    """
    symbol = _normalize_ticker(ticker)
    if quantity <= 0:
        raise ValidationError("quantity must be positive")

    try:
        cached = state.price_cache.fresh_price(symbol)
    except PriceUnavailableError as exc:
        raise PriceUnavailable(f"No fresh price available for {symbol}") from exc
    price = cached.price
    gross = money(price * quantity)

    profile = await get_profile(state.db)
    if side == "buy":
        if profile.cash_balance < gross:
            raise InsufficientCash("Not enough cash to complete this trade")
        new_cash = money(profile.cash_balance - gross)
    else:
        position = await get_position(state.db, symbol)
        held = position.quantity if position is not None else Decimal(0)
        if held < quantity:
            raise InsufficientShares("Not enough shares to complete this trade")
        new_cash = money(profile.cash_balance + gross)

    executed_at = datetime.now(UTC).isoformat()
    async with state.db.transaction():
        await set_cash_balance(state.db, new_cash)
        if side == "buy":
            await upsert_position_buy(state.db, symbol, quantity, price)
        else:
            await reduce_position_sell(state.db, symbol, quantity)
        await insert_trade(state.db, symbol, side, quantity, price, executed_at)
        total_value = new_cash
        for position in await get_positions(state.db):
            total_value += current_price(state.price_cache, position) * position.quantity
        total_value = money(total_value)
        await insert_snapshot(state.db, total_value)

    return TradeResponse(
        ticker=symbol,
        side=side,
        quantity=float(quantity),
        price=float(money(price)),
        executed_at=executed_at,
        cash_balance=float(new_cash),
        total_value=float(total_value),
    )
