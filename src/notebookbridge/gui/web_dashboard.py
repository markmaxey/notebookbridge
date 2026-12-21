"""FastAPI Web Dashboard application factory and management class."""

from __future__ import annotations

import asyncio
import contextlib
import html
import math
from typing import TYPE_CHECKING, Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from notebookbridge import __version__
from notebookbridge.adapters.web.routers.metrics import router as metrics_router
from notebookbridge.adapters.web.routers.ws import router as ws_router
from notebookbridge.domain.exceptions import DomainError
from notebookbridge.gui.targets import execute_target_ingestion
from notebookbridge.services.event_hub import EventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

_LOCALHOST_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

_DASHBOARD_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>NotebookBridge Web Dashboard</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            margin: 2rem auto;
            max-width: 960px;
            padding: 0 1rem;
            background: #f4f6f8;
            color: #1f2937;
        }
        header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 1.5rem;
        }
        h1 { color: #1a73e8; margin: 0; font-size: 1.75rem; }
        .badge {
            display: inline-block;
            padding: 0.25rem 0.65rem;
            border-radius: 999px;
            background: #e0f2fe;
            color: #0369a1;
            font-size: 0.875rem;
            font-weight: 600;
        }
        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
            gap: 1rem;
            margin-bottom: 1rem;
        }
        .card {
            background: #ffffff;
            padding: 1.25rem;
            border-radius: 10px;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
            margin-bottom: 1rem;
        }
        .metric-value { font-size: 1.5rem; font-weight: 700; color: #111827; }
        form { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
        input {
            padding: 0.5rem 0.75rem;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 0.95rem;
        }
        button {
            padding: 0.55rem 1rem;
            border: none;
            border-radius: 6px;
            background: #1a73e8;
            color: #ffffff;
            font-weight: 600;
            cursor: pointer;
        }
        ul#events { list-style: none; padding: 0; margin: 0; max-height: 320px; overflow-y: auto; }
        ul#events li {
            padding: 0.5rem 0;
            border-bottom: 1px solid #f1f5f9;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 0.875rem;
        }
    </style>
</head>
<body>
    <header>
        <h1>NotebookBridge Web Dashboard</h1>
        <div>
            <span id="app-version" class="badge">v__APP_VERSION__</span>
            <span id="status" class="badge">Active</span>
            <span id="ws-status-indicator" class="badge">Connecting...</span>
        </div>
    </header>
    <div class="grid">
        <div class="card">
            <h2>Pipeline Status</h2>
            <p>Pipeline: <strong id="pipeline-status">active</strong></p>
            <p>Events Buffered: <strong id="event-count">0</strong></p>
            <p>Version: <strong>v__APP_VERSION__</strong></p>
        </div>
        <div class="card">
            <h2>System Telemetry</h2>
            <p>CPU Usage: <span id="cpu-percent" class="metric-value">--</span>%</p>
            <p>RAM Usage: <span id="ram-usage" class="metric-value">--</span> MB</p>
        </div>
    </div>
    <div class="card">
        <h2>Emit Pipeline Event</h2>
        <form id="emit-event-form">
            <input id="event-type-input" name="event_type" type="text"
                   value="manual_ping" placeholder="Event type" required>
            <input id="event-payload-input" name="payload" type="text"
                   value='{"source":"dashboard"}' placeholder="JSON payload">
            <button id="emit-event-btn" type="submit">Emit Event</button>
        </form>
        <p id="emit-feedback"></p>
    </div>
    <div class="card">
        <h2>Real-Time Event Feed</h2>
        <ul id="events"></ul>
    </div>
    <script>
        (function () {
            const eventsList = document.getElementById("events");
            const eventCountEl = document.getElementById("event-count");
            const pipelineStatusEl = document.getElementById("pipeline-status");
            const wsIndicatorEl = document.getElementById("ws-status-indicator");
            const cpuEl = document.getElementById("cpu-percent");
            const ramEl = document.getElementById("ram-usage");
            const emitForm = document.getElementById("emit-event-form");
            const eventTypeInput = document.getElementById("event-type-input");
            const eventPayloadInput = document.getElementById("event-payload-input");
            const emitFeedbackEl = document.getElementById("emit-feedback");

            function renderEventItem(evt) {
                const li = document.createElement("li");
                const ts = evt.timestamp || new Date().toISOString();
                const payloadText = JSON.stringify(evt.payload || {});
                li.textContent = "[" + ts + "] " + evt.event_type + " " + payloadText;
                eventsList.prepend(li);
            }

            function renderMetrics(m) {
                if (typeof m.cpu_percent === "number" && Number.isFinite(m.cpu_percent)) {
                    cpuEl.textContent = m.cpu_percent.toFixed(1);
                }
                if (typeof m.ram_usage_mb === "number" && Number.isFinite(m.ram_usage_mb)) {
                    ramEl.textContent = m.ram_usage_mb.toFixed(1);
                }
            }

            async function hydrateInitialState() {
                try {
                    const statusRes = await fetch("/api/v1/status");
                    if (statusRes.ok) {
                        const s = await statusRes.json();
                        pipelineStatusEl.textContent = s.pipeline_status || "active";
                        eventCountEl.textContent = String(s.event_count || 0);
                    }
                } catch (_err) { /* ignore initial status fetch errors */ }
                try {
                    const metricsRes = await fetch("/api/v1/metrics");
                    if (metricsRes.ok) {
                        renderMetrics(await metricsRes.json());
                    }
                } catch (_err) { /* ignore initial metrics fetch errors */ }
                try {
                    const eventsRes = await fetch("/api/v1/events");
                    if (eventsRes.ok) {
                        const items = await eventsRes.json();
                        eventsList.textContent = "";
                        items.forEach(renderEventItem);
                        eventCountEl.textContent = String(items.length);
                    }
                } catch (_err) { /* ignore initial events fetch errors */ }
            }

            const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
            const wsBase = wsProto + "//" + window.location.host;

            const statusWs = new WebSocket(wsBase + "/ws/status");
            statusWs.onopen = function () {
                wsIndicatorEl.textContent = "Connected";
            };
            statusWs.onclose = function () {
                wsIndicatorEl.textContent = "Disconnected";
            };
            statusWs.onmessage = function (msg) {
                try {
                    const evt = JSON.parse(msg.data);
                    renderEventItem(evt);
                    const currentCount = parseInt(eventCountEl.textContent || "0", 10);
                    const nextCount = (Number.isNaN(currentCount) ? 0 : currentCount) + 1;
                    eventCountEl.textContent = String(nextCount);
                } catch (_err) { /* ignore malformed status frame */ }
            };

            const metricsWs = new WebSocket(wsBase + "/ws/metrics");
            metricsWs.onmessage = function (msg) {
                try {
                    renderMetrics(JSON.parse(msg.data));
                } catch (_err) { /* ignore malformed metrics frame */ }
            };

            emitForm.addEventListener("submit", async function (e) {
                e.preventDefault();
                const eventType = eventTypeInput.value.trim();
                if (!eventType) { return; }
                let payloadObj = {};
                const rawPayload = eventPayloadInput.value.trim();
                if (rawPayload) {
                    try {
                        const parsed = JSON.parse(rawPayload);
                        payloadObj = (
                            parsed && typeof parsed === "object" && !Array.isArray(parsed)
                        )
                            ? parsed
                            : { value: parsed };
                    } catch (_err) {
                        payloadObj = { message: rawPayload };
                    }
                }
                try {
                    const res = await fetch("/api/v1/events/emit", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ event_type: eventType, payload: payloadObj }),
                    });
                    if (res.ok) {
                        emitFeedbackEl.textContent = "Published: " + eventType;
                    } else {
                        emitFeedbackEl.textContent = "Publish failed (" + res.status + ")";
                    }
                } catch (_err) {
                    emitFeedbackEl.textContent = "Publish failed (network error)";
                }
            });

            hydrateInitialState();
        })();
    </script>
</body>
</html>"""


_MAX_PAYLOAD_DEPTH = 64


def _reject_non_finite_floats(value: Any, *, depth: int = 0) -> None:  # noqa: ANN401
    """Reject NaN/Infinity floats in JSON payloads before EventHub broadcast."""
    if depth > _MAX_PAYLOAD_DEPTH:
        msg = f"payload nesting depth exceeds maximum allowed limit ({_MAX_PAYLOAD_DEPTH})"
        raise ValueError(msg)
    if isinstance(value, float) and not math.isfinite(value):
        msg = "payload must not contain non-finite floats (NaN, Infinity, -Infinity)"
        raise ValueError(msg)
    if isinstance(value, dict):
        for item in value.values():
            _reject_non_finite_floats(item, depth=depth + 1)
    elif isinstance(value, list | tuple):
        for item in value:
            _reject_non_finite_floats(item, depth=depth + 1)


def _sanitize_validation_errors(value: Any) -> Any:  # noqa: ANN401
    """Replace non-finite floats in FastAPI validation error payloads so JSON encoding succeeds."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {k: _sanitize_validation_errors(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [_sanitize_validation_errors(v) for v in value]
    if isinstance(value, BaseException):
        return str(value)
    return value


class EventEmitRequest(BaseModel):
    """Payload schema for POST /api/v1/events/emit."""

    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_type")
    @classmethod
    def _validate_event_type(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            msg = "event_type must not be empty or whitespace"
            raise ValueError(msg)
        return stripped

    @field_validator("payload")
    @classmethod
    def _validate_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        _reject_non_finite_floats(value)
        return value


class RemoteIngestRequest(BaseModel):
    """Payload schema for POST /api/v1/jobs/ingest."""

    target_backend: str
    target_endpoint: str = ""
    target_api_key: str = ""
    vault_dir: str | None = None
    max_words: int = Field(default=500_000, gt=0)
    consolidation_mode: str = "full_sync"
    documents: list[dict[str, str]] = Field(default_factory=list)


def _execute_standalone_ingest(request: RemoteIngestRequest) -> dict[str, Any]:
    """Execute remote ingestion request via shared execute_target_ingestion helper."""
    return execute_target_ingestion(
        target_backend=request.target_backend,
        documents=request.documents,
        target_endpoint=request.target_endpoint,
        target_api_key=request.target_api_key,
        vault_dir=request.vault_dir,
        max_words=request.max_words,
        consolidation_mode=request.consolidation_mode,
        gateway=None,
    )


class WebDashboard:
    """Manager class for FastAPI Web Dashboard."""

    def __init__(
        self,
        event_hub: EventHub | None = None,
        metrics_collector: SystemMetricsCollector | None = None,
        *,
        allow_origins: list[str] | None = None,
        job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None,
    ) -> None:
        """Initialize WebDashboard with dependencies and FastAPI app instance."""
        self.event_hub: EventHub = event_hub if event_hub is not None else EventHub()
        self.metrics_collector: SystemMetricsCollector | None = metrics_collector
        self.job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = job_executor
        self.app: FastAPI = create_app(
            event_hub=self.event_hub,
            metrics_collector=self.metrics_collector,
            allow_origins=allow_origins,
            job_executor=job_executor,
        )


async def _run_ingest_job(
    request: RemoteIngestRequest,
    hub: EventHub,
    executor: Callable[[RemoteIngestRequest], dict[str, Any]],
) -> dict[str, Any]:
    """Execute a remote ingestion job and publish lifecycle events to EventHub."""
    await hub.publish_event(
        "pipeline_progress",
        {
            "progress": 10,
            "stage": f"Starting remote ingestion ({request.target_backend})",
        },
    )
    try:
        result = await asyncio.to_thread(executor, request)
    except Exception as exc:
        await hub.publish_event(
            "pipeline_error",
            {"stage": "Remote ingestion failed", "error": str(exc)},
        )
        if isinstance(exc, DomainError):
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        raise

    await hub.publish_event(
        "pipeline_completed",
        {
            "progress": 100,
            "stage": "Ingestion complete",
            "bundles_count": result.get("bundles_count", 0),
            "status": result.get("status", "completed"),
        },
    )
    return result


def create_app(
    event_hub: EventHub | None = None,
    metrics_collector: SystemMetricsCollector | None = None,
    *,
    allow_origins: list[str] | None = None,
    job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None,
) -> FastAPI:
    """Create and configure FastAPI application for NotebookBridge Web Dashboard."""
    hub = event_hub if event_hub is not None else EventHub()
    metrics_coll = metrics_collector if metrics_collector is not None else SystemMetricsCollector()

    app = FastAPI(title="NotebookBridge Web Dashboard", version=__version__)

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": _sanitize_validation_errors(exc.errors())},
        )

    if allow_origins is None:
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=_LOCALHOST_ORIGIN_REGEX,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    else:
        allow_credentials = "*" not in allow_origins
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allow_origins,
            allow_credentials=allow_credentials,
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
        return {"status": "ok", "version": __version__}

    @app.get("/api/v1/status")
    async def get_status() -> dict[str, Any]:
        """Pipeline status and statistics endpoint."""
        recent_events = hub.get_recent_events(limit=100)
        return {
            "status": "ok",
            "version": __version__,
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

    @app.post("/api/v1/jobs/ingest")
    async def ingest_job(request: RemoteIngestRequest) -> dict[str, Any]:
        """Execute a remote ingestion job via injected executor or standalone fallback."""
        executor = job_executor if job_executor is not None else _execute_standalone_ingest
        return await _run_ingest_job(request, hub, executor)

    @app.get("/", response_class=HTMLResponse)
    async def get_dashboard_html() -> str:
        """Serve single-page HTML dashboard UI."""
        return _DASHBOARD_HTML_TEMPLATE.replace("__APP_VERSION__", html.escape(__version__))

    return app


class _NoSignalUvicornServer(uvicorn.Server):
    """Uvicorn server subclass that skips OS signal handler registration."""

    @contextlib.contextmanager
    def capture_signals(self) -> Generator[None, None, None]:
        """No-op signal capture context manager for embedded/background servers."""
        yield


def create_dashboard_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    dashboard: WebDashboard | None = None,
    *,
    install_signals: bool = True,
) -> uvicorn.Server:
    """Create a configured uvicorn.Server instance for WebDashboard."""
    target_dashboard = dashboard if dashboard is not None else WebDashboard()
    config = uvicorn.Config(
        target_dashboard.app,
        host=host,
        port=port,
        log_level="info",
    )
    if install_signals:
        return uvicorn.Server(config)
    return _NoSignalUvicornServer(config)


def serve_web_dashboard(
    host: str = "127.0.0.1",
    port: int = 8000,
    dashboard: WebDashboard | None = None,
) -> None:
    """Run the WebDashboard ASGI server until shutdown."""
    server = create_dashboard_server(
        host=host,
        port=port,
        dashboard=dashboard,
        install_signals=True,
    )
    server.run()
