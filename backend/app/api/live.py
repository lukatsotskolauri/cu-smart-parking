from contextlib import aclosing, suppress
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.services.live import OccupancyFeed, get_occupancy_feed

#: Mounted without the /api prefix.
router = APIRouter()


@router.websocket("/ws/occupancy")
async def occupancy(
    websocket: WebSocket, feed: Annotated[OccupancyFeed, Depends(get_occupancy_feed)]
) -> None:
    """Spot statuses, as public as GET /api/zones: first all of them, then only the changes.

    {"at": "2026-12-18T09:45:00+04:00", "spots": {"17": "leaving_soon"},
     "leaving": {"17": "2026-12-18T09:55:00+04:00"}}
    """
    await websocket.accept()

    # Whichever ends first, sending or the connection, stops the other.
    async with anyio.create_task_group() as tasks:

        async def send() -> None:
            with suppress(WebSocketDisconnect):
                async with aclosing(feed.updates()) as updates:
                    async for update in updates:
                        await websocket.send_json(
                            {
                                "at": update.at.isoformat(),
                                "spots": update.changes,
                                "leaving": {
                                    spot: when.isoformat() for spot, when in update.leaving.items()
                                },
                            }
                        )
            tasks.cancel_scope.cancel()

        tasks.start_soon(send)
        async for _ in websocket.iter_text():
            pass  # clients have nothing to say
        tasks.cancel_scope.cancel()
