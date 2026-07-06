from fastapi import APIRouter, Request

from ..market.cache import PriceCache

router = APIRouter()


@router.get("/api/health")
async def health(request: Request) -> dict[str, str]:
    cache: PriceCache = request.app.state.price_cache
    return {
        "status": "ok",
        "market_data": "ready" if cache.all_fresh() else "starting",
        "llm": getattr(request.app.state, "llm_status", "disabled"),
    }

