from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ..market.cache import CachedPrice, PriceCache

router = APIRouter()
HEARTBEAT_SECONDS = 15.0


def _price_payload(entry: CachedPrice) -> dict[str, object]:
    timestamp = entry.as_of or entry.received_at
    return {
        "ticker": entry.symbol,
        "price": float(entry.price),
        "previous_price": float(entry.previous_price),
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "direction": entry.direction,
    }


def _sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


def _merge_latest(
    current: list[CachedPrice], newer: list[CachedPrice]
) -> list[CachedPrice]:
    merged = {entry.symbol: entry for entry in current}
    merged.update({entry.symbol: entry for entry in newer})
    return list(merged.values())


async def price_event_stream(
    cache: PriceCache, heartbeat_seconds: float = HEARTBEAT_SECONDS
) -> AsyncIterator[str]:
    if heartbeat_seconds <= 0:
        raise ValueError("heartbeat_seconds must be positive")
    queue = cache.subscribe()
    try:
        yield _sse(
            "snapshot",
            {"prices": [_price_payload(entry) for entry in cache.snapshot()]},
        )
        while True:
            try:
                changed = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
                continue
            while not queue.empty():
                changed = _merge_latest(changed, queue.get_nowait())
            yield _sse(
                "price_update",
                {"prices": [_price_payload(entry) for entry in changed]},
            )
    finally:
        cache.unsubscribe(queue)


@router.get("/api/stream/prices")
async def stream_prices(request: Request) -> StreamingResponse:
    cache: PriceCache = request.app.state.price_cache
    return StreamingResponse(
        price_event_stream(cache),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
