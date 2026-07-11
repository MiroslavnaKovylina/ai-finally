from __future__ import annotations

from ..db import WatchItem, add_watch, get_watchlist, remove_watch
from ..errors import UnsupportedSymbol, ValidationError
from ..market import PriceCache, UnsupportedSymbolError, normalize_symbols
from ..models import WatchlistEntry, WatchlistResponse
from .context import AppState


def _normalize_ticker(ticker: str) -> str:
    try:
        (symbol,) = normalize_symbols([ticker])
    except UnsupportedSymbolError as exc:
        raise UnsupportedSymbol(f"Symbol {exc.symbol} is not supported") from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return symbol


def _entry(cache: PriceCache, item: WatchItem) -> WatchlistEntry:
    status = cache.status(item.ticker)
    cached = cache.get(item.ticker)
    price = float(cached.price) if cached is not None else None
    return WatchlistEntry(
        ticker=item.ticker,
        price=price,
        price_status=status,
        added_at=item.added_at,
    )


async def watchlist_get(state: AppState) -> WatchlistResponse:
    items = await get_watchlist(state.db)
    return WatchlistResponse(
        tickers=[_entry(state.price_cache, item) for item in items]
    )


async def watchlist_add(state: AppState, ticker: str) -> tuple[WatchlistEntry, bool]:
    """Idempotently add a ticker. Returns (entry, created)."""
    symbol = _normalize_ticker(ticker)
    async with state.db.transaction():
        item, created = await add_watch(state.db, symbol)
    return _entry(state.price_cache, item), created


async def watchlist_remove(state: AppState, ticker: str) -> None:
    """Idempotently remove a ticker from the watchlist."""
    symbol = _normalize_ticker(ticker)
    async with state.db.transaction():
        await remove_watch(state.db, symbol)
