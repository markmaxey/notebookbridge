"""Event-loop-safe GUI pipeline coordinator, target factories, and audio gateway fallbacks."""

from __future__ import annotations

import asyncio
import concurrent.futures
import inspect
import logging
import re
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.gui.web_dashboard import WebDashboard, create_dashboard_server
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.services.target_engine import TargetProviderRegistry
from notebookbridge.services.validation import PreflightValidator

if TYPE_CHECKING:
    from collections.abc import Callable

    import flet as ft
    import uvicorn

    from notebookbridge.domain.audio_studio import (
        AudioOverviewArtifactHandle,
        PodcastHostProfile,
        TranscriptSegment,
    )
    from notebookbridge.domain.protocols import NotebookLMGateway
    from notebookbridge.gui.state import GuiWorkspaceState

logger = logging.getLogger(__name__)

T = TypeVar("T")

_DASHBOARD_START_TIMEOUT_SECONDS = 5.0
_DASHBOARD_STOP_TIMEOUT_SECONDS = 5.0


class ObsidianTargetProvider(TargetProvider):
    """TargetProvider adapter wrapping ObsidianExporter for local Obsidian vaults."""

    def __init__(
        self,
        vault_dir: Path | str,
        exporter: ObsidianExporter | None = None,
    ) -> None:
        self.vault_dir: Path = Path(vault_dir).expanduser()
        self.exporter: ObsidianExporter = exporter or ObsidianExporter()

    def target_name(self) -> str:
        """Return the unique backend identifier."""
        return "obsidian"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure an Obsidian vault subdirectory exists for title and return its ID."""
        cleaned = re.sub(r"[^\w\s-]", "", title).strip()
        folder_name = re.sub(r"[-\s]+", "_", cleaned).strip("_").lower() or "notebook_vault"
        target_dir = self.vault_dir / folder_name
        target_dir.mkdir(parents=True, exist_ok=True)
        return folder_name

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Export a SourceDocument into the Obsidian vault notebook folder."""
        target_dir = self.vault_dir / notebook_id if notebook_id else self.vault_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        hash_prefix = document.content_hash.hash_value[:8] if document.content_hash else ""
        exported_path = self.exporter.export_document(
            document,
            target_dir,
            hash_prefix=hash_prefix,
        )
        return str(exported_path)

    def list_notebooks(self) -> list[dict[str, str]]:
        """List available notebook folders in the Obsidian vault directory."""
        if not self.vault_dir.exists():
            return []
        return [
            {"id": entry.name, "title": entry.name}
            for entry in sorted(self.vault_dir.iterdir())
            if entry.is_dir()
        ]


def build_target_provider(
    backend: str,
    *,
    base_url: str = "",
    api_key: str = "",
    vault_dir: Path | None = None,
    gateway: NotebookLMGateway | None = None,
) -> TargetProvider:
    """Factory building a TargetProvider instance for the selected backend."""
    normalized = backend.strip().lower().replace("_", "").replace("-", "").replace(" ", "")
    if normalized == "notebooklm":
        if gateway is None:
            msg = (
                "NotebookLM target requires an authenticated NotebookLMGateway. "
                "Select LocalRAG, AnythingLLM, or Obsidian for local/REST targets."
            )
            raise ValidationError(msg)
        return NotebookLMTargetProvider(gateway=gateway)
    if normalized == "anythingllm":
        resolved_url = base_url.strip() or "http://localhost:3001"
        return AnythingLLMProvider(base_url=resolved_url, api_key=api_key or None)
    if normalized == "localrag":
        resolved_url = base_url.strip() or "http://localhost:8000"
        return LocalRAGProvider(base_url=resolved_url)
    if normalized == "obsidian":
        resolved_vault = (
            Path(vault_dir).expanduser()
            if vault_dir is not None
            else Path.home() / ".notebookbridge" / "obsidian_vault"
        )
        return ObsidianTargetProvider(vault_dir=resolved_vault)

    msg = f"Unsupported target backend '{backend}'."
    raise ValidationError(msg)


class UnconfiguredAudioGateway:
    """Fallback AudioGatewayProtocol raising actionable guidance when no gateway is injected."""

    def trigger_audio_overview(
        self,
        notebook_id: str,
        host_profile: PodcastHostProfile,
    ) -> AudioOverviewArtifactHandle:
        """Raise ValidationError explaining that an AudioGateway must be configured."""
        _ = (notebook_id, host_profile)
        msg = (
            "Audio Studio gateway is not configured. Connect an authenticated NotebookLM "
            "gateway or inject an AudioGatewayProtocol implementation."
        )
        raise ValidationError(msg)


class UnconfiguredAudioDownloadGateway:
    """Fallback AudioDownloadGatewayProtocol raising actionable guidance when unconfigured."""

    def download_audio_and_transcript(
        self,
        handle: AudioOverviewArtifactHandle,
        target_dir: Path,
    ) -> tuple[Path, Path, list[TranscriptSegment]]:
        """Raise ValidationError explaining that an AudioDownloadGateway must be configured."""
        _ = (handle, target_dir)
        msg = (
            "Audio download gateway is not configured. Connect an authenticated NotebookLM "
            "gateway or inject an AudioDownloadGatewayProtocol implementation."
        )
        raise ValidationError(msg)


class PipelineCoordinator:
    """Event-loop-safe coordinator for background GUI tasks, ingestion, and WebDashboard."""

    def __init__(
        self,
        event_hub: HardenedEventHub | None = None,
        metrics_collector: SystemMetricsCollector | None = None,
    ) -> None:
        self.event_hub: HardenedEventHub = (
            event_hub if event_hub is not None else HardenedEventHub()
        )
        self.metrics_collector: SystemMetricsCollector = (
            metrics_collector if metrics_collector is not None else SystemMetricsCollector()
        )
        self.dashboard_url: str | None = None
        self._dashboard_server: uvicorn.Server | None = None
        self._dashboard_thread: threading.Thread | None = None
        self._tray_scheduler: Any = None
        self._server_lock = threading.Lock()

    @staticmethod
    def _page_has_running_loop(page: ft.Page | None) -> bool:
        if page is None:
            return False
        try:
            loop = page.session.connection.loop
        except Exception:  # noqa: BLE001
            return False
        else:
            return bool(loop.is_running())

    def is_page_loop_running(self, page: ft.Page | None) -> bool:
        """Return True when page is attached to a running Flet asyncio event loop."""
        return self._page_has_running_loop(page)

    @staticmethod
    def _invoke_callable(
        fn: Callable[..., T],
        *args: Any,  # noqa: ANN401
        **kwargs: Any,  # noqa: ANN401
    ) -> T:
        if not inspect.iscoroutinefunction(fn):
            return fn(*args, **kwargs)
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(fn(*args, **kwargs))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, fn(*args, **kwargs)).result()

    @staticmethod
    async def _invoke_async(
        fn: Callable[..., T],
        *args: Any,  # noqa: ANN401
        **kwargs: Any,  # noqa: ANN401
    ) -> T:
        if inspect.iscoroutinefunction(fn):
            return await fn(*args, **kwargs)
        return await asyncio.to_thread(fn, *args, **kwargs)

    @staticmethod
    def _run_sync_with_callbacks(
        invoke: Callable[[], T],
        on_complete: Callable[[T], None] | None,
        on_error: Callable[[BaseException], None] | None,
    ) -> T | None:
        try:
            result = invoke()
        except BaseException as exc:
            if on_error is not None:
                on_error(exc)
                return None
            raise
        if on_complete is not None:
            on_complete(result)
        return result

    def run_background_task(
        self,
        fn: Callable[..., T],
        *args: Any,  # noqa: ANN401
        page: ft.Page | None = None,
        on_complete: Callable[[T], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> T | None:
        """Execute fn off the Flet UI loop when live, or inline deterministically when headless."""
        if page is not None and self._page_has_running_loop(page):

            async def _run_on_page_loop() -> None:
                try:
                    result = await self._invoke_async(fn, *args, **kwargs)
                except BaseException as exc:  # noqa: BLE001
                    if on_error is not None:
                        on_error(exc)
                    return
                if on_complete is not None:
                    on_complete(result)

            page.run_task(_run_on_page_loop)
            return None

        return self._run_sync_with_callbacks(
            lambda: self._invoke_callable(fn, *args, **kwargs),
            on_complete,
            on_error,
        )

    def run_ingestion(
        self,
        workspace_state: GuiWorkspaceState,
        *,
        target_gateway: NotebookLMGateway | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
        """Run preflight, checkpointing, consolidation, target upload, and atomic state save."""

        def _emit(
            progress: int,
            stage: str,
            event_type: str = "pipeline_progress",
            extra: dict[str, Any] | None = None,
        ) -> None:
            if progress_callback is not None:
                progress_callback(progress, stage)
            payload: dict[str, Any] = {"progress": progress, "stage": stage}
            if extra:
                payload.update(extra)
            self.event_hub.publish_sync(PipelineEvent(event_type=event_type, payload=payload))

        workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
        workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)

        _emit(5, "Validating environment health")
        health = PreflightValidator().check_environment_health(
            path=workspace_state.state_dir,
            min_disk_gb=0.001,
        )
        if not health.is_valid:
            msg = "; ".join(health.errors) or "Preflight environment validation failed."
            raise ValidationError(msg)

        session_id = f"gui_{uuid4().hex[:8]}"
        checkpoint_path = workspace_state.state_dir / "session_checkpoint.json"
        recovery = SessionRecoveryEngine(checkpoint_path)
        recovery.create_checkpoint(
            session_id,
            {
                "target_backend": workspace_state.target_backend,
                "max_words": workspace_state.max_words,
                "mode": workspace_state.consolidation_mode.value,
            },
        )

        _emit(20, "Collecting selected documents")
        documents = self._collect_documents(workspace_state)
        state_file = workspace_state.state_dir / "state.json"

        if not documents:
            recovery.purge_checkpoint()
            _emit(100, "Ingestion complete", event_type="pipeline_completed", extra={"skipped": 1})
            return {
                "status": "skipped",
                "documents_count": 0,
                "bundles_count": 0,
                "uploaded": [],
                "state_file": str(state_file),
            }

        for doc in documents:
            recovery.record_progress(session_id, doc.id, "loaded")

        _emit(50, "Consolidating source bundles")
        consolidation = ConsolidationService(default_max_words=workspace_state.max_words)
        notebook_title = f"NotebookBridge {workspace_state.target_backend}"
        bundles = consolidation.consolidate(
            documents,
            notebook_name=notebook_title,
            max_words=workspace_state.max_words,
            mode=workspace_state.consolidation_mode,
        )
        workspace_state.consolidated_bundles = bundles
        recovery.record_progress(session_id, "consolidation", "consolidated")

        _emit(75, f"Uploading bundles to {workspace_state.target_backend}")
        provider = build_target_provider(
            workspace_state.target_backend,
            base_url=workspace_state.target_endpoint,
            api_key=workspace_state.target_api_key,
            vault_dir=workspace_state.downloads_dir / "obsidian_vault",
            gateway=target_gateway,
        )
        registry = TargetProviderRegistry()
        registry.register(provider)

        uploaded: list[dict[str, str]] = []
        state_repo = AtomicJsonStateRepository(state_file)
        for bundle in bundles:
            bundle_doc = SourceDocument(
                id=bundle.id,
                title=bundle.title,
                content=bundle.content,
                metadata=ContextMetadata(title=bundle.title, is_local=True),
                content_hash=bundle.composite_hash,
            )
            remote_nb_id, remote_doc_id = registry.auto_create_and_upload(
                provider.target_name(),
                notebook_title,
                bundle_doc,
            )
            content_hash = bundle.composite_hash or ContentHash.from_payload(bundle.content)
            workspace_state.ingestion_state.register_source(
                source_id=bundle.id,
                content_hash=content_hash,
                notebooklm_id=remote_doc_id,
            )
            uploaded.append(
                {
                    "bundle_id": bundle.id,
                    "notebook_id": remote_nb_id,
                    "remote_doc_id": remote_doc_id,
                }
            )
            recovery.record_progress(session_id, bundle.id, "uploaded")

        state_repo.save(workspace_state.ingestion_state)
        recovery.purge_checkpoint()

        _emit(
            100,
            "Ingestion complete",
            event_type="pipeline_completed",
            extra={"bundles_count": len(bundles)},
        )
        return {
            "status": "completed",
            "documents_count": len(documents),
            "bundles_count": len(bundles),
            "uploaded": uploaded,
            "state_file": str(state_file),
        }

    @staticmethod
    def _collect_documents(workspace_state: GuiWorkspaceState) -> list[SourceDocument]:
        docs: list[SourceDocument] = list(workspace_state.extracted_documents)
        seen_ids = {doc.id for doc in docs if doc.id}

        for item in workspace_state.candidate_sources:
            if not item.get("selected", True) or item.get("is_mock"):
                continue
            cid = str(item.get("id", "")).strip() or f"src_{len(docs) + 1}"
            if cid in seen_ids:
                continue

            title = str(item.get("title", cid))
            raw_path = str(item.get("path_or_url", "")).strip()
            content = str(item.get("content", "")).strip()
            is_local = False

            if not content and raw_path:
                candidate_path = Path(raw_path)
                if candidate_path.is_file():
                    content = candidate_path.read_text(encoding="utf-8", errors="ignore").strip()
                    is_local = True

            if not content:
                content = str(item.get("content_preview", "")).strip() or title

            docs.append(
                SourceDocument(
                    id=cid,
                    title=title,
                    content=content,
                    metadata=ContextMetadata(
                        source_url=raw_path,
                        title=title,
                        is_local=is_local or not raw_path.startswith(("http://", "https://")),
                    ),
                )
            )
            seen_ids.add(cid)

        return docs

    def start_dashboard_server(self, host: str = "127.0.0.1", port: int = 0) -> str:
        """Start an in-process WebDashboard uvicorn server in a daemon thread and return its URL."""
        with self._server_lock:
            if (
                self._dashboard_server is not None
                and self._dashboard_thread is not None
                and self._dashboard_thread.is_alive()
                and self.dashboard_url is not None
            ):
                return self.dashboard_url

            dashboard = WebDashboard(
                event_hub=self.event_hub,
                metrics_collector=self.metrics_collector,
            )
            server = create_dashboard_server(
                host=host,
                port=port,
                dashboard=dashboard,
                install_signals=False,
            )
            thread = threading.Thread(
                target=server.run,
                name="notebookbridge-web-dashboard",
                daemon=True,
            )
            thread.start()

            deadline = time.monotonic() + _DASHBOARD_START_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if server.started and getattr(server, "servers", None):
                    break
                if not thread.is_alive():
                    break
                time.sleep(0.02)

            if not server.started or not getattr(server, "servers", None):
                server.should_exit = True
                if thread.is_alive():
                    thread.join(timeout=1.0)
                msg = f"WebDashboard server failed to start on {host}:{port}."
                raise RuntimeError(msg)

            actual_port = port
            first_server = server.servers[0]
            if first_server.sockets:
                actual_port = int(first_server.sockets[0].getsockname()[1])

            self._dashboard_server = server
            self._dashboard_thread = thread
            self.dashboard_url = f"http://{host}:{actual_port}"

        with suppress(Exception):
            self.event_hub.publish_sync(
                PipelineEvent(
                    event_type="dashboard_started",
                    payload={"url": self.dashboard_url},
                )
            )
        return self.dashboard_url

    def stop_dashboard_server(self) -> None:
        """Stop the in-process WebDashboard server cleanly if running."""
        with self._server_lock:
            server = self._dashboard_server
            thread = self._dashboard_thread
            self._dashboard_server = None
            self._dashboard_thread = None
            self.dashboard_url = None

        if server is not None:
            server.should_exit = True
        if thread is not None and thread.is_alive():
            thread.join(timeout=_DASHBOARD_STOP_TIMEOUT_SECONDS)

    def attach_tray_scheduler(self, scheduler: Any) -> None:  # noqa: ANN401
        """Register an active TrayScheduler instance for lifecycle shutdown cleanup."""
        self._tray_scheduler = scheduler

    def shutdown(self) -> None:
        """Cleanly stop attached tray scheduler and in-process WebDashboard server."""
        if self._tray_scheduler is not None:
            for method_name in ("stop", "shutdown", "cancel"):
                stop_fn = getattr(self._tray_scheduler, method_name, None)
                if callable(stop_fn):
                    with suppress(Exception):
                        stop_fn()
                    break
            self._tray_scheduler = None

        self.stop_dashboard_server()
