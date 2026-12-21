"""WebSocket router for live pipeline status events streaming."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from typing import TYPE_CHECKING

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

if TYPE_CHECKING:
    from notebookbridge.services.event_hub import EventHub, PipelineEvent

logger = logging.getLogger(__name__)

router = APIRouter()
MAX_WS_QUEUE_SIZE = 256


@router.websocket("/ws/status")
async def websocket_status(websocket: WebSocket) -> None:
    """WebSocket endpoint streaming real-time PipelineEvent payloads."""
    await websocket.accept()
    hub: EventHub = websocket.app.state.event_hub
    queue: asyncio.Queue[PipelineEvent] = asyncio.Queue(maxsize=MAX_WS_QUEUE_SIZE)
    hub.subscribe(queue)
    try:
        while True:
            event = await queue.get()
            await websocket.send_json(event.to_dict())
    except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
        logger.debug("WebSocket client disconnected")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Error streaming WebSocket events: %s", exc)
    finally:
        with suppress(Exception):
            hub.unsubscribe(queue)
