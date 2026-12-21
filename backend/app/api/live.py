import asyncio
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.services.live import OccupancyFeed, get_occupancy_feed

#: Mounted without the /api prefix.
router = APIRouter()


@router.websocket("/ws/occupancy")
async def occupancy(
    websocket: WebSocket, feed: Annotated[OccupancyFeed, Depends(get_occupancy_feed)]
) -> None:
    """Spot statuses, as public as GET /api/zones: first all of them, then only the changes.

    {"at": "2026-12-18T09:45:00+04:00", "spots": {"17": "booked"}}
    """
    await websocket.accept()

    async def send() -> None:
        async with aclosing(feed.updates()) as updates:
            async for update in updates:
                await websocket.send_json({"at": update.at.isoformat(), "spots": update.changes})

    async def wait_for_disconnect() -> None:
        async for _ in websocket.iter_text():
            pass  # clients have nothing to say

    tasks = [asyncio.create_task(send()), asyncio.create_task(wait_for_disconnect())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
    for result in results:
        if isinstance(result, Exception) and not isinstance(result, WebSocketDisconnect):
            raise result
