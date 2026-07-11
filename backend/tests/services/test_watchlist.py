from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest

from app.errors import UnsupportedSymbol
from app.market.cache import PriceCache
from app.market.clock import ManualClock
from app.services import AppState, watchlist_add, watchlist_get, watchlist_remove

CacheBuilder = Callable[..., tuple[PriceCache, ManualClock]]
StateMaker = Callable[[PriceCache], AppState]


async def test_get_seeded_watchlist_available(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])

    result = await watchlist_get(state)

    assert len(result.tickers) == 10
    aapl = next(t for t in result.tickers if t.ticker == "AAPL")
    assert aapl.price_status == "available"
    assert aapl.price == 190.00


async def test_price_status_pending_has_null_price(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, _ = build_cache({"AAPL": Decimal("190.00")})  # TSLA never observed
    state = make_state(cache)

    result = await watchlist_get(state)

    tsla = next(t for t in result.tickers if t.ticker == "TSLA")
    assert tsla.price_status == "pending"
    assert tsla.price is None


async def test_price_status_stale_keeps_price(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    cache, clock = build_cache()
    clock.advance(3600)  # every entry now stale
    state = make_state(cache)

    result = await watchlist_get(state)

    aapl = next(t for t in result.tickers if t.ticker == "AAPL")
    assert aapl.price_status == "stale"
    assert aapl.price == 190.00


async def test_add_existing_is_not_created(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])

    entry, created = await watchlist_add(state, "aapl")

    assert entry.ticker == "AAPL"
    assert created is False


async def test_remove_then_add_is_created(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])
    await watchlist_remove(state, "AAPL")

    entry, created = await watchlist_add(state, "AAPL")

    assert created is True
    tickers = {t.ticker for t in (await watchlist_get(state)).tickers}
    assert "AAPL" in tickers


async def test_remove_is_idempotent(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])

    await watchlist_remove(state, "AAPL")
    await watchlist_remove(state, "AAPL")  # no error on second removal

    tickers = {t.ticker for t in (await watchlist_get(state)).tickers}
    assert "AAPL" not in tickers


async def test_add_unsupported_symbol(
    build_cache: CacheBuilder, make_state: StateMaker
) -> None:
    state = make_state(build_cache()[0])
    with pytest.raises(UnsupportedSymbol):
        await watchlist_add(state, "FAKE")
