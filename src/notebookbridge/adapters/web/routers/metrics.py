"""FastAPI router for system metrics REST endpoint and WebSockets streaming."""

from __future__ import annotations

import asyncio
import logging
import math
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect

if TYPE_CHECKING:
    from notebookbridge.services.metrics_service import SystemMetricsCollector

logger = logging.getLogger(__name__)

router = APIRouter()


def _sanitize_metrics_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Replace non-finite float values (NaN, Inf, -Inf) with 0.0 for JSON safety."""
    return {
        key: 0.0 if isinstance(val, float) and not math.isfinite(val) else val
        for key, val in payload.items()
    }


@router.get("/api/v1/metrics")
async def get_system_metrics(request: Request) -> dict[str, Any]:
    """Retrieve current system metrics (CPU, RAM)."""
    collector: SystemMetricsCollector = request.app.state.metrics_collector
    metrics = collector.collect_metrics()
    return _sanitize_metrics_payload(metrics.to_dict())


@router.websocket("/ws/metrics")
async def websocket_metrics(websocket: WebSocket) -> None:
    """WebSocket endpoint streaming periodic system metrics updates."""
    await websocket.accept()
    collector: SystemMetricsCollector = websocket.app.state.metrics_collector
    try:
        while True:
            metrics = collector.collect_metrics()
            await websocket.send_json(_sanitize_metrics_payload(metrics.to_dict()))
            await asyncio.sleep(1.0)
    except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
        logger.debug("WebSocket metrics client disconnected")
    except Exception as exc:  # noqa: BLE001
        logger.warning("Error streaming WebSocket metrics: %s", exc)
