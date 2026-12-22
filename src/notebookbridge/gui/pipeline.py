"""Event-loop-safe GUI pipeline coordinator, target factories, and audio gateway fallbacks."""

from __future__ import annotations

import asyncio
import concurrent.futures
import inspect
import json
import logging
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar
from uuid import uuid4

import httpx

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState, normalize_source_id_key
from notebookbridge.gui.targets import (
    ObsidianTargetProvider,
    build_target_provider,
    execute_target_ingestion,
)
from notebookbridge.gui.web_dashboard import (
    RemoteIngestRequest,
    WebDashboard,
    create_dashboard_server,
)
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.services.target_engine import TargetProviderRegistry
from notebookbridge.services.validation import PreflightValidator

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    import flet as ft
    import uvicorn

    from notebookbridge.domain.audio_studio import (
        AudioOverviewArtifactHandle,
        PodcastHostProfile,
        TranscriptSegment,
    )
    from notebookbridge.domain.protocols import NotebookLMGateway
    from notebookbridge.domain.target import TargetProvider
    from notebookbridge.gui.state import GuiWorkspaceState

logger = logging.getLogger(__name__)

T = TypeVar("T")

_DASHBOARD_START_TIMEOUT_SECONDS = 5.0
_DASHBOARD_STOP_TIMEOUT_SECONDS = 5.0
_HTTP_ERROR_STATUS = 400
_REMOTE_HTTP_OK = 200
_REMOTE_PROGRESS_START = 0
_REMOTE_PROGRESS_SUBMIT = 25
_REMOTE_PROGRESS_TELEMETRY = 75
_REMOTE_PROGRESS_COMPLETE = 100

__all__ = [
    "ObsidianTargetProvider",
    "PipelineCoordinator",
    "UnconfiguredAudioDownloadGateway",
    "UnconfiguredAudioGateway",
    "build_target_provider",
]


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


def _flag_auth_required_if_unauthenticated(exc: BaseException, state: object | None) -> None:
    msg = str(exc).lower()
    if ("not authenticated" in msg or "notebookbridge auth" in msg) and hasattr(
        state, "auth_required"
    ):
        setattr(state, "auth_required", True)  # noqa: B010


class PipelineCoordinator:
    """Event-loop-safe coordinator for background GUI tasks, ingestion, and WebDashboard."""

    def __init__(
        self,
        event_hub: HardenedEventHub | None = None,
        metrics_collector: SystemMetricsCollector | None = None,
        *,
        workspace_state: GuiWorkspaceState | None = None,
    ) -> None:
        self.event_hub: HardenedEventHub = (
            event_hub if event_hub is not None else HardenedEventHub()
        )
        self.metrics_collector: SystemMetricsCollector = (
            metrics_collector if metrics_collector is not None else SystemMetricsCollector()
        )
        self.workspace_state: GuiWorkspaceState | None = workspace_state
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
        except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
            raise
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
        workspace_state: object | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> T | None:
        """Execute fn off the Flet UI loop when live, or inline deterministically when headless."""
        target_ws_state = workspace_state if workspace_state is not None else self.workspace_state

        def _handle_error(exc: BaseException) -> None:
            _flag_auth_required_if_unauthenticated(exc, target_ws_state)
            if on_error is not None:
                on_error(exc)

        if page is not None and self._page_has_running_loop(page):

            async def _run_on_page_loop() -> None:
                try:
                    result = await self._invoke_async(fn, *args, **kwargs)
                except (asyncio.CancelledError, KeyboardInterrupt, SystemExit):
                    raise
                except BaseException as exc:  # noqa: BLE001
                    _handle_error(exc)
                    return
                if on_complete is not None:
                    on_complete(result)

            page.run_task(_run_on_page_loop)
            return None

        def _handle_sync() -> T:
            try:
                return self._invoke_callable(fn, *args, **kwargs)
            except BaseException as exc:
                _flag_auth_required_if_unauthenticated(exc, target_ws_state)
                raise

        return self._run_sync_with_callbacks(
            _handle_sync,
            on_complete,
            _handle_error if on_error is not None else None,
        )

    def run_ingestion(  # noqa: PLR0913
        self,
        workspace_state: GuiWorkspaceState,
        *,
        target_gateway: NotebookLMGateway | None = None,
        target_provider: TargetProvider | None = None,
        notebook_name: str | None = None,
        documents: Sequence[SourceDocument] | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
        """Run preflight, checkpointing, consolidation, target upload, and atomic state save."""
        try:
            return self._run_ingestion_inner(
                workspace_state,
                target_gateway=target_gateway,
                target_provider=target_provider,
                notebook_name=notebook_name,
                documents=documents,
                progress_callback=progress_callback,
            )
        except BaseException as exc:
            msg = str(exc).lower()
            if "not authenticated" in msg or "notebookbridge auth" in msg:
                workspace_state.auth_required = True
            raise

    def _run_ingestion_inner(  # noqa: PLR0913
        self,
        workspace_state: GuiWorkspaceState,
        *,
        target_gateway: NotebookLMGateway | None = None,
        target_provider: TargetProvider | None = None,
        notebook_name: str | None = None,
        documents: Sequence[SourceDocument] | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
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
        collected_documents = (
            list(documents) if documents is not None else self._collect_documents(workspace_state)
        )
        state_file = workspace_state.state_dir / "state.json"

        if not collected_documents:
            recovery.purge_checkpoint()
            _emit(100, "Ingestion complete", event_type="pipeline_completed", extra={"skipped": 1})
            return {
                "status": "skipped",
                "documents_count": 0,
                "bundles_count": 0,
                "uploaded": [],
                "state_file": str(state_file),
            }

        for doc in collected_documents:
            recovery.record_progress(session_id, doc.id, "loaded")

        _emit(50, "Consolidating source bundles")
        consolidation = ConsolidationService(default_max_words=workspace_state.max_words)
        notebook_title = (
            notebook_name or workspace_state.active_notebook or ""
        ).strip() or f"NotebookBridge {workspace_state.target_backend}"
        bundles = consolidation.consolidate(
            collected_documents,
            notebook_name=notebook_title,
            max_words=workspace_state.max_words,
            mode=workspace_state.consolidation_mode,
        )
        workspace_state.consolidated_bundles = bundles
        recovery.record_progress(session_id, "consolidation", "consolidated")

        _emit(75, f"Uploading bundles to {workspace_state.target_backend}")
        provider = (
            target_provider
            if target_provider is not None
            else build_target_provider(
                workspace_state.target_backend,
                base_url=workspace_state.target_endpoint,
                api_key=workspace_state.target_api_key,
                vault_dir=workspace_state.downloads_dir / "obsidian_vault",
                gateway=target_gateway,
            )
        )
        registry = TargetProviderRegistry()
        registry.register(provider)

        uploaded: list[dict[str, str]] = []
        state_repo = AtomicJsonStateRepository(state_file)
        staged_state = IngestionState(entries=dict(workspace_state.ingestion_state.entries))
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
            staged_state.register_source(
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

        state_repo.save(staged_state)
        workspace_state.ingestion_state = staged_state
        recovery.purge_checkpoint()

        _emit(
            100,
            "Ingestion complete",
            event_type="pipeline_completed",
            extra={"bundles_count": len(bundles)},
        )
        return {
            "status": "completed",
            "documents_count": len(collected_documents),
            "bundles_count": len(bundles),
            "uploaded": uploaded,
            "state_file": str(state_file),
        }

    def run_target_compaction(  # noqa: PLR0913
        self,
        workspace_state: GuiWorkspaceState,
        *,
        notebook_name: str | None = None,
        target_provider: TargetProvider | None = None,
        added_or_updated: Sequence[SourceDocument] = (),
        removed_source_ids: Sequence[str] = (),
        obsolete_remote_ids: Sequence[str] = (),
        dry_run: bool = False,
    ) -> CompactionResult:
        """Execute single-notebook compaction engine on workspace mutations."""
        engine = SingleNotebookCompactionEngine()

        provider = target_provider
        if provider is None:
            provider = build_target_provider(
                workspace_state.target_backend,
                base_url=workspace_state.target_endpoint,
                api_key=workspace_state.target_api_key,
                vault_dir=workspace_state.downloads_dir / "obsidian_vault",
            )

        title = (
            notebook_name or workspace_state.active_notebook or ""
        ).strip() or f"NotebookBridge {workspace_state.target_backend}"
        added_ids = {
            normalize_source_id_key(doc.id or doc.source_id)
            for doc in added_or_updated
            if doc.id or doc.source_id
        }
        ingestion_state = workspace_state.ingestion_state
        registered_ids = (
            {normalize_source_id_key(k) for k in ingestion_state.sources}
            if ingestion_state is not None and hasattr(ingestion_state, "sources")
            else set()
        )
        existing_sources = [
            doc
            for doc in workspace_state.extracted_documents
            if (
                not added_ids
                or normalize_source_id_key(doc.id or doc.source_id) not in added_ids
                or normalize_source_id_key(doc.id or doc.source_id) in registered_ids
            )
        ]
        return engine.apply_source_mutations(
            notebook_name=title,
            added_or_updated=added_or_updated,
            removed_source_ids=removed_source_ids,
            existing_sources=existing_sources,
            target_provider=provider,
            archive_dir=workspace_state.downloads_dir / "archives",
            max_words=workspace_state.max_words,
            dry_run=dry_run,
            obsolete_remote_ids=obsolete_remote_ids,
        )

    def execute_target_pipeline(  # noqa: PLR0913
        self,
        workspace_state: GuiWorkspaceState,
        *,
        notebook_name: str | None = None,
        target_provider: TargetProvider | None = None,
        added_or_updated: Sequence[SourceDocument] = (),
        removed_source_ids: Sequence[str] = (),
        obsolete_remote_ids: Sequence[str] = (),
        dry_run: bool = False,
    ) -> CompactionResult | dict[str, Any]:
        """Execute target pipeline with compaction when auto_compaction is enabled."""
        if workspace_state.auto_compaction:
            return self.run_target_compaction(
                workspace_state,
                notebook_name=notebook_name,
                target_provider=target_provider,
                added_or_updated=added_or_updated,
                removed_source_ids=removed_source_ids,
                obsolete_remote_ids=obsolete_remote_ids,
                dry_run=dry_run,
            )
        return self.run_ingestion(
            workspace_state,
            target_provider=target_provider,
            notebook_name=notebook_name,
            documents=added_or_updated or None,
        )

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

            if not content and raw_path and not raw_path.startswith(("http://", "https://")):
                candidate_path = Path(raw_path)
                try:
                    if candidate_path.is_file():
                        content = candidate_path.read_text(
                            encoding="utf-8", errors="ignore"
                        ).strip()
                        is_local = True
                except (OSError, ValueError):
                    pass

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

    def execute_remote_request(
        self,
        request: RemoteIngestRequest,
        *,
        target_gateway: NotebookLMGateway | None = None,
    ) -> dict[str, Any]:
        """Execute a RemoteIngestRequest on behalf of the in-process WebDashboard."""

        def _publish_progress(pct: int, stage: str) -> None:
            self.event_hub.publish_sync(
                PipelineEvent(
                    event_type="pipeline_progress",
                    payload={"progress": pct, "stage": stage},
                )
            )

        return execute_target_ingestion(
            target_backend=request.target_backend,
            documents=request.documents,
            target_endpoint=request.target_endpoint,
            target_api_key=request.target_api_key,
            vault_dir=request.vault_dir,
            max_words=request.max_words,
            consolidation_mode=request.consolidation_mode,
            gateway=target_gateway,
            progress_callback=_publish_progress,
        )

    @staticmethod
    def _serialize_remote_documents(documents: list[SourceDocument]) -> list[dict[str, str]]:
        return [
            {
                "id": doc.id,
                "title": doc.title,
                "content": doc.content,
                "source_url": doc.metadata.source_url if doc.metadata else doc.url,
            }
            for doc in documents
        ]

    @staticmethod
    def _post_remote_ingest(
        normalized_endpoint: str,
        request_payload: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            response = httpx.post(
                f"{normalized_endpoint}/api/v1/jobs/ingest",
                json=request_payload,
                timeout=30.0,
            )
        except httpx.HTTPError as exc:
            msg = f"Remote ingestion request failed for {normalized_endpoint}: {exc}"
            raise ValidationError(msg) from exc

        if response.status_code >= _HTTP_ERROR_STATUS:
            detail = ""
            with suppress(Exception):
                body = response.json()
                if isinstance(body, dict):
                    detail = str(body.get("detail", "")).strip()
            msg = (
                f"Remote ingestion failed with HTTP {response.status_code}: "
                f"{detail or response.text or 'Unknown error'}"
            )
            raise ValidationError(msg)

        try:
            result = response.json()
        except ValueError as exc:
            msg = f"Remote ingestion returned invalid JSON from {normalized_endpoint}: {exc}"
            raise ValidationError(msg) from exc
        if not isinstance(result, dict):
            msg = (
                f"Remote ingestion returned unexpected JSON type "
                f"{type(result).__name__} from {normalized_endpoint}."
            )
            raise ValidationError(msg)
        return result

    @staticmethod
    def _event_dedup_key(ev_type: str, ev_ts: str, payload: dict[str, Any]) -> tuple[str, str, str]:
        norm_type = "pipeline_progress" if ev_type == "remote_pipeline_stage" else ev_type
        norm_payload = dict(payload)
        if "remote_progress" in norm_payload and "progress" not in norm_payload:
            norm_payload["progress"] = norm_payload.pop("remote_progress")
        return (
            norm_type,
            ev_ts,
            json.dumps(norm_payload, sort_keys=True, default=str),
        )

    def _forward_remote_events(
        self,
        normalized_endpoint: str,
        *,
        min_progress: int = 0,
    ) -> None:
        with suppress(httpx.HTTPError, ValueError):
            events_resp = httpx.get(f"{normalized_endpoint}/api/v1/events", timeout=10.0)
            if events_resp.status_code != _REMOTE_HTTP_OK:
                return
            remote_events = events_resp.json()
            if not isinstance(remote_events, list):
                return
            existing_keys = {
                self._event_dedup_key(ev.event_type, ev.timestamp, ev.payload)
                for ev in self.event_hub.get_recent_events(limit=100)
            }
            last_pct = min_progress
            for item in remote_events:
                if not isinstance(item, dict):
                    continue
                ev_type = str(item.get("event_type", "")).strip()
                if not ev_type or ev_type == "pipeline_completed":
                    continue
                ev_ts = str(item.get("timestamp", ""))
                raw_payload = item.get("payload")
                ev_payload = dict(raw_payload) if isinstance(raw_payload, dict) else {}
                original_key = self._event_dedup_key(ev_type, ev_ts, ev_payload)
                if original_key in existing_keys:
                    continue

                if ev_type == "pipeline_progress":
                    remote_pct = ev_payload.get("progress")
                    if (
                        isinstance(remote_pct, int)
                        and not isinstance(remote_pct, bool)
                        and (remote_pct <= last_pct or remote_pct >= _REMOTE_PROGRESS_COMPLETE)
                    ):
                        ev_type = "remote_pipeline_stage"
                        ev_payload.pop("progress", None)
                        ev_payload["remote_progress"] = remote_pct
                    elif isinstance(remote_pct, int) and not isinstance(remote_pct, bool):
                        last_pct = remote_pct

                self.event_hub.publish_sync(
                    PipelineEvent(
                        event_type=ev_type,
                        payload=ev_payload,
                        timestamp=ev_ts or PipelineEvent(event_type=ev_type).timestamp,
                    )
                )
                existing_keys.add(original_key)
                existing_keys.add(self._event_dedup_key(ev_type, ev_ts, ev_payload))

    def run_remote_ingestion(
        self,
        workspace_state: GuiWorkspaceState,
        endpoint: str,
        *,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> dict[str, Any]:
        """Dispatch collected documents to a remote WebDashboard /api/v1/jobs/ingest endpoint."""
        normalized_endpoint = endpoint.strip().rstrip("/")
        if not normalized_endpoint:
            msg = "Remote server endpoint must not be empty."
            raise ValidationError(msg)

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

        _emit(_REMOTE_PROGRESS_START, f"Connecting to remote server {normalized_endpoint}")
        documents = self._collect_documents(workspace_state)
        request_payload: dict[str, Any] = {
            "target_backend": workspace_state.target_backend,
            "target_endpoint": workspace_state.target_endpoint,
            "target_api_key": workspace_state.target_api_key,
            "vault_dir": str(workspace_state.downloads_dir / "obsidian_vault"),
            "max_words": workspace_state.max_words,
            "consolidation_mode": workspace_state.consolidation_mode.value,
            "documents": self._serialize_remote_documents(documents),
        }

        _emit(_REMOTE_PROGRESS_SUBMIT, f"Submitting remote ingestion job to {normalized_endpoint}")
        result = self._post_remote_ingest(normalized_endpoint, request_payload)

        _emit(_REMOTE_PROGRESS_TELEMETRY, "Fetching remote pipeline telemetry")
        self._forward_remote_events(
            normalized_endpoint,
            min_progress=_REMOTE_PROGRESS_TELEMETRY,
        )

        _emit(
            _REMOTE_PROGRESS_COMPLETE,
            "Ingestion complete",
            event_type="pipeline_completed",
            extra={
                "bundles_count": result.get("bundles_count", 0),
                "remote_endpoint": normalized_endpoint,
            },
        )
        return result

    def start_dashboard_server(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        *,
        target_gateway: NotebookLMGateway | None = None,
    ) -> str:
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
                job_executor=lambda req: self.execute_remote_request(
                    req,
                    target_gateway=target_gateway,
                ),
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
            url_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
            self.dashboard_url = f"http://{url_host}:{actual_port}"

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
        with self._server_lock:
            self._tray_scheduler = scheduler

    def shutdown(self) -> None:
        """Cleanly stop attached tray scheduler and in-process WebDashboard server."""
        with self._server_lock:
            scheduler = self._tray_scheduler
            self._tray_scheduler = None

        if scheduler is not None:
            for method_name in ("stop", "shutdown", "cancel"):
                stop_fn = getattr(scheduler, method_name, None)
                if callable(stop_fn):
                    with suppress(Exception):
                        stop_fn()
                    break

        self.stop_dashboard_server()
