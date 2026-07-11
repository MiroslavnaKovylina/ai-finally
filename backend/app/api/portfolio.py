from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Request

from ..models import HistoryResponse, PortfolioResponse, TradeRequest, TradeResponse
from ..services import AppState, execute_trade, get_history, get_portfolio

router = APIRouter()


def _state(request: Request) -> AppState:
    return cast(AppState, request.app.state)


@router.get("/api/portfolio", response_model=PortfolioResponse)
async def read_portfolio(request: Request) -> PortfolioResponse:
    return await get_portfolio(_state(request))


@router.post("/api/portfolio/trade", response_model=TradeResponse)
async def post_trade(request: Request, body: TradeRequest) -> TradeResponse:
    return await execute_trade(_state(request), body.ticker, body.side, body.quantity)


@router.get("/api/portfolio/history", response_model=HistoryResponse)
async def read_history(request: Request) -> HistoryResponse:
    return await get_history(_state(request))
