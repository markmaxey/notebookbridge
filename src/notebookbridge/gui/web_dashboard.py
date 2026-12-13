"""FastAPI Web Dashboard application factory and management class."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from notebookbridge.adapters.web.routers.metrics import router as metrics_router
from notebookbridge.adapters.web.routers.ws import router as ws_router
from notebookbridge.services.event_hub import EventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector


class EventEmitRequest(BaseModel):
    """Payload schema for POST /api/v1/events/emit."""

    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class WebDashboard:
    """Manager class for FastAPI Web Dashboard."""

    def __init__(
        self,
        event_hub: EventHub | None = None,
        metrics_collector: SystemMetricsCollector | None = None,
    ) -> None:
        """Initialize WebDashboard with dependencies and FastAPI app instance."""
        self.event_hub: EventHub = event_hub or EventHub()
        self.metrics_collector: SystemMetricsCollector | None = metrics_collector
        self.app: FastAPI = create_app(
            event_hub=self.event_hub,
            metrics_collector=self.metrics_collector,
        )


def create_app(
    event_hub: EventHub | None = None,
    metrics_collector: SystemMetricsCollector | None = None,
) -> FastAPI:
    """Create and configure FastAPI application for NotebookLM Web Dashboard."""
    hub = event_hub if event_hub is not None else EventHub()
    metrics_coll = metrics_collector if metrics_collector is not None else SystemMetricsCollector()

    app = FastAPI(title="NotebookBridge Web Dashboard", version="3.2.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.event_hub = hub
    app.state.metrics_collector = metrics_coll

    app.include_router(ws_router)
    app.include_router(metrics_router)

    @app.get("/health")
    async def health_check() -> dict[str, str]:
        """Health check endpoint returning system status and version."""
        return {"status": "ok", "version": "3.2.0"}

    @app.get("/api/v1/status")
    async def get_status() -> dict[str, Any]:
        """Pipeline status and statistics endpoint."""
        recent_events = hub.get_recent_events(limit=100)
        return {
            "status": "ok",
            "version": "3.2.0",
            "pipeline_status": "active",
            "event_count": len(recent_events),
            "subscriber_count": hub.subscriber_count,
        }

    @app.get("/api/v1/events")
    async def get_events(limit: int = 50) -> list[dict[str, Any]]:
        """Retrieve recent pipeline events from EventHub."""
        events = hub.get_recent_events(limit=limit)
        return [e.to_dict() for e in events]

    @app.post("/api/v1/events/emit")
    async def emit_event(request: EventEmitRequest) -> dict[str, Any]:
        """Publish a new event to EventHub."""
        event = await hub.publish_event(request.event_type, request.payload)
        return {
            "status": "published",
            "event": event.to_dict(),
            "event_type": event.event_type,
            "payload": event.payload,
            "timestamp": event.timestamp,
        }

    @app.get("/", response_class=HTMLResponse)
    async def get_dashboard_html() -> str:
        """Serve single-page HTML dashboard UI."""
        return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>NotebookLM Web Dashboard</title>
    <style>
        body { font-family: sans-serif; margin: 2rem; background: #f4f6f8; color: #333; }
        h1 { color: #1a73e8; }
        .card { background: white; padding: 1rem; border-radius: 8px; margin-bottom: 1rem; }
    </style>
</head>
<body>
    <h1>NotebookLM Web Dashboard</h1>
    <div class="card">
        <h2>Pipeline Status</h2>
        <p>Status: <span id="status">Active</span></p>
        <p>Version: 1.1.0</p>
    </div>
    <div class="card">
        <h2>Real-Time Event Feed</h2>
        <ul id="events"></ul>
    </div>
</body>
</html>"""

    return app
