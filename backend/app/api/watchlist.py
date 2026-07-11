from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Request, Response, status

from ..models import WatchlistAddRequest, WatchlistEntry, WatchlistResponse
from ..services import AppState, watchlist_add, watchlist_get, watchlist_remove

router = APIRouter()


def _state(request: Request) -> AppState:
    return cast(AppState, request.app.state)


@router.get("/api/watchlist", response_model=WatchlistResponse)
async def read_watchlist(request: Request) -> WatchlistResponse:
    return await watchlist_get(_state(request))


@router.post("/api/watchlist", response_model=WatchlistEntry)
async def add_ticker(
    request: Request, body: WatchlistAddRequest, response: Response
) -> WatchlistEntry:
    entry, created = await watchlist_add(_state(request), body.ticker)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return entry


@router.delete("/api/watchlist/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticker(request: Request, ticker: str) -> Response:
    await watchlist_remove(_state(request), ticker)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
