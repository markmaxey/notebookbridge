"""FastAPI router for system metrics REST endpoint and WebSockets streaming."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect

if TYPE_CHECKING:
    from notebooklm.services.metrics_service import SystemMetricsCollector

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/v1/metrics")
async def get_system_metrics(request: Request) -> dict[str, Any]:
    """Retrieve current system metrics (CPU, RAM, vector count, search latency)."""
    collector: SystemMetricsCollector = request.app.state.metrics_collector
    metrics = collector.collect_metrics()
    return metrics.to_dict()


@router.websocket("/ws/metrics")
async def websocket_metrics(websocket: WebSocket) -> None:
    """WebSocket endpoint streaming periodic system metrics updates."""
    await websocket.accept()
    collector: SystemMetricsCollector = websocket.app.state.metrics_collector
    try:
        while True:
            metrics = collector.collect_metrics()
            await websocket.send_json(metrics.to_dict())
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
        logger.debug("WebSocket metrics client disconnected")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Error streaming WebSocket metrics: %s", exc)
