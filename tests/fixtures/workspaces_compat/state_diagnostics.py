"""State, Settings & Diagnostics workspace builder."""

from __future__ import annotations

import importlib
import json
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import flet as ft
from flet.controls.context import _context_page

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.playwright_gateway import resolve_default_playwright_profile_dir
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.models import ConsolidatedSource, ContextMetadata, SourceDocument
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.pipeline import build_target_provider
from notebookbridge.gui.state import WorkspaceName
from ._base import BaseWorkspace
from notebookbridge.services.validation import PreflightValidator, ValidationResult
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextvars import ContextVar

    from notebookbridge.domain.state import StateEntry


@dataclass
class _SettingsControls:
    max_words_field: ft.TextField
    state_dir_field: ft.TextField
    downloads_dir_field: ft.TextField
    log_level_dropdown: ft.Dropdown
    auto_compaction_switch: ft.Switch
    target_backend_dropdown: ft.Dropdown
    config_path_field: ft.TextField
    settings_status: ft.Text


@dataclass
class _InspectorControls:
    summary_text: ft.Text
    filter_dropdown: ft.Dropdown
    search_field: ft.TextField
    history_path_field: ft.TextField
    entries_column: ft.Column
    inspector_status: ft.Text


@dataclass(frozen=True)
class _RetrySnapshot:
    target_backend: str
    target_endpoint: str
    target_api_key: str
    state_dir: Path
    downloads_dir: Path
    target_gateway: Any
    extracted_documents: tuple[SourceDocument, ...]
    consolidated_bundles: tuple[ConsolidatedSource, ...]


class StateDiagnosticsWorkspace(BaseWorkspace):
    """Workspace 6: State Inspector, Settings & Overrides, and Preflight & Diagnostics."""

    workspace_name = WorkspaceName.STATE_SETTINGS_DIAGNOSTICS

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self._settings_status_message: str = "Settings synchronized."
        self._inspector_status_message: str = "State repository synchronized."
        self._active_inspector: SourceInspectorDashboard | None = None

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for State, Settings & Diagnostics."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("State Inspector", self._build_state_inspector_tab()),
                        ("Settings & Overrides", self._build_settings_overrides_tab()),
                        ("Preflight & Diagnostics", self._build_preflight_diagnostics_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _snapshot_retry_context(self) -> _RetrySnapshot:
        return _RetrySnapshot(
            target_backend=self.state.target_backend,
            target_endpoint=self.state.target_endpoint,
            target_api_key=self.state.target_api_key,
            state_dir=self.state.state_dir,
            downloads_dir=self.state.downloads_dir,
            target_gateway=getattr(self.app, "_target_gateway", None),
            extracted_documents=tuple(self.state.extracted_documents),
            consolidated_bundles=tuple(self.state.consolidated_bundles),
        )

    @staticmethod
    def _resolve_retry_document(source_id: str, snapshot: _RetrySnapshot) -> SourceDocument:
        doc = next((d for d in snapshot.extracted_documents if d.id == source_id), None)
        if doc is not None:
            return doc

        bundle = next((b for b in snapshot.consolidated_bundles if b.id == source_id), None)
        if bundle is not None:
            return SourceDocument(
                id=bundle.id,
                title=bundle.title,
                content=bundle.content,
                metadata=ContextMetadata(title=bundle.title, is_local=True),
                content_hash=bundle.composite_hash,
            )

        return SourceDocument(
            id=source_id,
            title=source_id,
            content=source_id,
            metadata=ContextMetadata(title=source_id, is_local=True),
        )

    def _build_retry_handler(
        self, snapshot_ref: list[_RetrySnapshot]
    ) -> Callable[[str], str] | None:
        custom_handler = getattr(self.app, "_retry_handler", None)
        if callable(custom_handler):
            return custom_handler

        snapshot = snapshot_ref[0]
        backend_norm = snapshot.target_backend.strip().lower()
        has_gateway = snapshot.target_gateway is not None
        has_local_target = backend_norm == "obsidian" or (
            backend_norm in ("localrag", "anythingllm") and bool(snapshot.target_endpoint.strip())
        )
        if not (has_gateway or has_local_target):
            return None

        def _provider_retry(source_id: str) -> str:
            active = snapshot_ref[0]
            provider = build_target_provider(
                active.target_backend,
                base_url=active.target_endpoint,
                api_key=active.target_api_key,
                vault_dir=active.downloads_dir / "obsidian_vault",
                gateway=active.target_gateway,
            )
            notebook_id = provider.ensure_notebook_exists(f"NotebookBridge {active.target_backend}")
            doc = self._resolve_retry_document(source_id, active)
            return provider.upload_document(notebook_id, doc)

        return _provider_retry

    @staticmethod
    def _render_inspector_rows(
        inspector: SourceInspectorDashboard,
        controls: _InspectorControls,
        on_retry_single: Callable[[str], None],
        on_inspect_single: Callable[[str], None] | None = None,
    ) -> None:
        stats = inspector.get_stats()
        controls.summary_text.value = (
            f"Total: {stats.total_sources} | Synced: {stats.synced_sources} | "
            f"Pending: {stats.pending_sources}"
        )
        items = inspector.get_sources(
            filter_status=str(controls.filter_dropdown.value or "ALL"),
            search_query=str(controls.search_field.value or ""),
        )
        if not items:
            controls.entries_column.controls = [ft.Text("No matching state entries.", italic=True)]
            return
        rows: list[ft.Control] = []
        for vm in items:
            status_tag = "SYNCED" if vm.is_synced else "FAILED"
            row_text = (
                f"{vm.source_id} | {status_tag} | remote={vm.notebooklm_source_id or 'none'} | "
                f"words={vm.word_count} | tokens={vm.estimated_tokens}"
            )
            if vm.error_message:
                row_text = f"{row_text} | error={vm.error_message}"
            row_actions: list[ft.Control] = []
            if on_inspect_single is not None:
                row_actions.append(
                    ft.TextButton(
                        "Inspect",
                        tooltip=f"Inspect {vm.source_id}",
                        on_click=lambda _e, sid=vm.source_id: on_inspect_single(sid),
                    )
                )
            row_actions.append(
                ft.TextButton(
                    "Retry",
                    tooltip=f"Retry {vm.source_id}",
                    on_click=lambda _e, sid=vm.source_id: on_retry_single(sid),
                )
            )
            rows.append(
                ft.Row(
                    controls=[
                        ft.Text(row_text, expand=True),
                        ft.Row(controls=row_actions, spacing=4),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                )
            )
        controls.entries_column.controls = rows

    def _build_inspector_actions(
        self,
        inspector: SourceInspectorDashboard,
        state_repo: AtomicJsonStateRepository,
        controls: _InspectorControls,
        refresh_fn: Callable[[], None],
        on_retry_failed: Callable[[Any], None],
    ) -> ft.Row:
        def _on_export_history(_e: Any) -> None:  # noqa: ANN401
            try:
                raw_path = (controls.history_path_field.value or "").strip()
                out_path = Path(
                    raw_path or str(self.state.downloads_dir / "sync_history.json")
                ).expanduser()
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(inspector.export_sync_history_json(), encoding="utf-8")
                self._inspector_status_message = f"Exported sync history JSON to {out_path}"
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.inspector_status)
                self._inspector_status_message = str(controls.inspector_status.value or "")

        def _on_refresh_state(_e: Any) -> None:  # noqa: ANN401
            try:
                loaded = state_repo.load()
                self.state.ingestion_state = loaded
                inspector.load_state(loaded)
                refresh_fn()
                self._inspector_status_message = "Reloaded state.json from disk."
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.inspector_status)
                self._inspector_status_message = str(controls.inspector_status.value or "")

        return ft.Row(
            controls=[
                ft.FilledButton(
                    "Retry Failed Entries",
                    icon=ft.Icons.REFRESH,
                    on_click=on_retry_failed,
                ),
                ft.OutlinedButton(
                    "Export Sync History JSON",
                    icon=ft.Icons.DOWNLOAD,
                    on_click=_on_export_history,
                ),
                ft.TextButton(
                    "Refresh State",
                    icon=ft.Icons.SYNC,
                    on_click=_on_refresh_state,
                ),
            ],
            spacing=10,
        )

    def _make_retry_callbacks(
        self,
        inspector: SourceInspectorDashboard,
        snapshot_ref: list[_RetrySnapshot],
        controls: _InspectorControls,
        refresh_fn: Callable[[], None],
    ) -> tuple[Callable[[str], None], Callable[[Any], None]]:
        def _on_retry_single(source_id: str) -> None:
            snapshot_ref[0] = self._snapshot_retry_context()
            page = getattr(self.app, "_page", None)
            if self.coordinator.is_page_loop_running(page):
                self._inspector_status_message = f"Retrying entry '{source_id}'..."
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()

            def _complete(ok: bool) -> None:  # noqa: FBT001
                refresh_fn()
                self._inspector_status_message = (
                    f"Retried entry '{source_id}' successfully."
                    if ok
                    else f"Retry failed for entry '{source_id}'."
                )
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()

            def _error(exc: BaseException) -> None:
                self.record_error(exc, controls.inspector_status)
                self._inspector_status_message = str(controls.inspector_status.value or "")

            self.coordinator.run_background_task(
                inspector.retry_sync_entry,
                source_id,
                page=page,
                on_complete=_complete,
                on_error=_error,
            )

        def _on_retry_failed(_e: Any) -> None:  # noqa: ANN401
            snapshot_ref[0] = self._snapshot_retry_context()
            page = getattr(self.app, "_page", None)
            if self.coordinator.is_page_loop_running(page):
                self._inspector_status_message = "Retrying pending/failed entries..."
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()

            def _complete(retried: int) -> None:
                refresh_fn()
                self._inspector_status_message = (
                    f"Retried {retried} pending/failed state entry(ies)."
                )
                controls.inspector_status.value = self._inspector_status_message
                self.update_page()

            def _error(exc: BaseException) -> None:
                self.record_error(exc, controls.inspector_status)
                self._inspector_status_message = str(controls.inspector_status.value or "")

            self.coordinator.run_background_task(
                inspector.batch_retry_failed,
                page=page,
                on_complete=_complete,
                on_error=_error,
            )

        return _on_retry_single, _on_retry_failed

    def _show_source_inspection_dialog(
        self,
        inspector: SourceInspectorDashboard,
        source_id: str,
        status_text: ft.Text,
    ) -> None:
        details = inspector.get_detailed_source_inspection(source_id)
        if not details:
            self._inspector_status_message = f"No inspection details found for '{source_id}'."
            status_text.value = self._inspector_status_message
            self.update_page()
            return
        preview = str(details.get("content_preview") or "No content preview available.")
        summary_body = "\n".join(
            [
                f"Source ID: {details.get('source_id', source_id)}",
                f"file_type: {details.get('file_type', 'txt')}",
                f"char_count: {details.get('char_count', 0)}",
                f"word_count: {details.get('word_count', 0)}",
                f"estimated_tokens: {details.get('estimated_tokens', 0)}",
                f"content_hash: {details.get('content_hash', '')}",
                f"sync_attempts: {details.get('sync_attempts', 0)}",
                f"content_preview:\n{preview}",
            ]
        )
        active_page = getattr(self.app, "_page", None)
        if active_page is not None:

            def _close_inspect(_ev: Any) -> None:  # noqa: ANN401
                popped = active_page.pop_dialog()
                if popped is None:
                    dlg.open = False
                    active_page.update()

            dlg = ft.AlertDialog(
                title=ft.Text(f"Source Inspection: {source_id}"),
                content=ft.Column(
                    controls=[ft.Text(summary_body, selectable=True)],
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[ft.TextButton("Close", on_click=_close_inspect)],
            )
            active_page.show_dialog(dlg)
        else:
            self._inspector_status_message = summary_body
            status_text.value = summary_body
            self.update_page()

    def _build_state_inspector_tab(self) -> ft.Control:  # noqa: PLR0915
        state_file = self.state.state_dir / "state.json"
        state_repo = AtomicJsonStateRepository(state_file)
        if state_file.exists() and not self.state.ingestion_state.entries:
            self.state.ingestion_state = state_repo.load()

        snapshot_ref: list[_RetrySnapshot] = [self._snapshot_retry_context()]
        inspector = SourceInspectorDashboard(
            state=self.state.ingestion_state,
            retry_handler=self._build_retry_handler(snapshot_ref),
            state_repo=state_repo,
        )
        self._active_inspector = inspector
        for doc in self.state.extracted_documents:
            file_fmt = (
                doc.metadata.file_format.lstrip(".")
                if doc.metadata and doc.metadata.file_format
                else "txt"
            )
            inspector.set_source_content(doc.id, doc.content, file_type=file_fmt or "txt")
        for bundle in self.state.consolidated_bundles:
            inspector.set_source_content(bundle.id, bundle.content)

        controls = _InspectorControls(
            summary_text=ft.Text("", weight=ft.FontWeight.BOLD),
            filter_dropdown=ft.Dropdown(
                label="Sync Status Filter",
                value="ALL",
                options=[
                    ft.dropdown.Option("ALL"),
                    ft.dropdown.Option("SYNCED"),
                    ft.dropdown.Option("PENDING"),
                    ft.dropdown.Option("FAILED"),
                ],
            ),
            search_field=ft.TextField(label="Search State Entries", value=""),
            history_path_field=ft.TextField(
                label="Sync History Export Path",
                value=str(self.state.downloads_dir / "sync_history.json"),
                expand=True,
            ),
            entries_column=ft.Column(spacing=6),
            inspector_status=ft.Text(self._inspector_status_message, italic=True),
        )

        retry_single_holder: list[Callable[[str], None]] = []

        def _refresh_view() -> None:
            self._render_inspector_rows(
                inspector,
                controls,
                retry_single_holder[0],
                lambda sid: self._show_source_inspection_dialog(
                    inspector, sid, controls.inspector_status
                ),
            )

        on_retry_single, on_retry_failed = self._make_retry_callbacks(
            inspector, snapshot_ref, controls, _refresh_view
        )
        retry_single_holder.append(on_retry_single)
        _refresh_view()

        def _on_filter_select(e: Any) -> None:  # noqa: ANN401
            selected = (
                getattr(e, "data", None)
                or getattr(controls.filter_dropdown, "value", None)
                or "ALL"
            )
            controls.filter_dropdown.value = str(selected)
            _refresh_view()
            self.update_page()

        def _on_search_change(e: Any) -> None:  # noqa: ANN401
            val = getattr(e.control, "value", None)
            controls.search_field.value = str(
                val if val is not None else (getattr(e, "data", "") or "")
            )
            _refresh_view()
            self.update_page()

        controls.filter_dropdown.on_select = _on_filter_select
        controls.search_field.on_change = _on_search_change

        actions_row = self._build_inspector_actions(
            inspector, state_repo, controls, _refresh_view, on_retry_failed
        )

        upsert_sid_field = ft.TextField(label="Source ID", expand=True)
        upsert_hash_field = ft.TextField(label="Content Hash", expand=True)
        upsert_nlmid_field = ft.TextField(label="NotebookLM ID", expand=True)
        upsert_url_field = ft.TextField(label="Source URL (optional)", expand=True)
        upsert_status = ft.Text("", italic=True)

        def _on_upsert_entry(_e: Any) -> None:  # noqa: ANN401
            sid = (upsert_sid_field.value or "").strip()
            chash = (upsert_hash_field.value or "").strip()
            nlmid = (upsert_nlmid_field.value or "").strip()
            surl = (upsert_url_field.value or "").strip()
            if not sid or not chash or not nlmid:
                upsert_status.value = "Source ID, Content Hash, and NotebookLM ID are required."
                self.update_page()
                return
            try:
                self.upsert_state_entry(
                    source_id=sid,
                    content_hash=chash,
                    notebooklm_id=nlmid,
                    url=surl,
                )
                inspector.load_state(self.state.ingestion_state)
                upsert_status.value = f"Upserted state entry: {sid}"
                _refresh_view()
            except Exception as exc:  # noqa: BLE001
                upsert_status.value = f"Failed to upsert entry: {exc}"
            self.update_page()

        upsert_btn = ft.FilledButton(
            "Upsert State Entry",
            icon=ft.Icons.ADD_TASK,
            on_click=_on_upsert_entry,
        )

        return ft.Column(
            controls=[
                controls.summary_text,
                ft.Row(controls=[controls.filter_dropdown, controls.search_field], spacing=10),
                ft.Row(
                    controls=[
                        controls.history_path_field,
                        ft.OutlinedButton(
                            "Browse History Export",
                            icon=ft.Icons.SAVE_ALT,
                            on_click=lambda _e: self._open_save_file_picker(
                                controls.history_path_field,
                                "Select Sync History Export File",
                                file_name="sync_history.json",
                                allowed_extensions=["json"],
                                status_text=controls.inspector_status,
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                actions_row,
                controls.inspector_status,
                ft.Divider(),
                ft.Text("Manual State Entry Registration", weight=ft.FontWeight.BOLD),
                ft.Row(controls=[upsert_sid_field, upsert_hash_field], spacing=8),
                ft.Row(controls=[upsert_nlmid_field, upsert_url_field], spacing=8),
                ft.Row(controls=[upsert_btn], spacing=8),
                upsert_status,
                ft.Divider(),
                controls.entries_column,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def upsert_state_entry(
        self,
        source_id: str,
        content_hash: str,
        notebooklm_id: str,
        url: str = "",
    ) -> StateEntry:
        """Upsert a state entry directly into state.json and update state inspector."""
        entry = self.state.upsert_state_entry(
            source_id=source_id,
            content_hash=content_hash,
            notebooklm_id=notebooklm_id,
            url=url,
        )
        if self._active_inspector is not None:
            self._active_inspector.load_state(self.state.ingestion_state)
        return entry

    def _get_config_val(self, key: str, default: Any) -> Any:  # noqa: ANN401
        if hasattr(self.app, "get_config_value"):
            val = self.app.get_config_value(key)
            if val is not None:
                return val
        return default

    def _set_app_config_override(self, key: str, value: Any) -> None:  # noqa: ANN401
        overrides = getattr(self.app, "_config_overrides", None)
        if isinstance(overrides, dict):
            overrides[key] = value
            sync_fn = getattr(self.app, "_sync_override_to_workspace_state", None)
            if callable(sync_fn):
                sync_fn(key, value)
        elif hasattr(self.app, "update_config_override"):
            self.app.update_config_override(key, value)

    def _apply_max_words(self, field: ft.TextField, raw_val: str) -> bool:
        try:
            parsed = int(raw_val.strip())
        except ValueError:
            field.error = "Enter a positive integer (> 0)."
            return False
        if parsed <= 0:
            field.error = "Enter a positive integer (> 0)."
            return False
        field.error = None
        self.state.max_words = parsed
        self._set_app_config_override("max_words", parsed)
        return True

    def _export_scrubbed_config(self, controls: _SettingsControls) -> None:
        raw_cfg: dict[str, Any] = {
            "max_words": self.state.max_words,
            "state_dir": str(self.state.state_dir),
            "downloads_dir": str(self.state.downloads_dir),
            "log_level": self.state.log_level,
            "auto_compaction": self.state.auto_compaction,
            "target_backend": self.state.target_backend,
            "target_endpoint": self.state.target_endpoint,
            "target_api_key": "[REDACTED_SECRET]" if self.state.target_api_key else "",
        }
        scrubbed: dict[str, Any] = {
            key: sanitize_pii(val) if isinstance(val, str) else val for key, val in raw_cfg.items()
        }
        out_path = Path(
            (controls.config_path_field.value or "").strip()
            or str(self.state.downloads_dir / "config_overrides.json")
        ).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(scrubbed, indent=2), encoding="utf-8")
        self._settings_status_message = f"Exported PII-scrubbed config to {out_path}"
        controls.settings_status.value = self._settings_status_message
        self.update_page()

    def _apply_imported_payload(
        self,
        payload: dict[str, Any],
        controls: _SettingsControls,
    ) -> None:
        if "max_words" in payload:
            raw_mw = payload["max_words"]
            if isinstance(raw_mw, bool) or not self._apply_max_words(
                controls.max_words_field, str(raw_mw)
            ):
                controls.max_words_field.error = "Enter a positive integer (> 0)."
                msg = f"Invalid max_words in imported configuration: {raw_mw!r}"
                raise ValueError(msg)
            controls.max_words_field.value = str(self.state.max_words)

        sd = payload.get("state_dir")
        if isinstance(sd, str) and sd and "[REDACTED_" not in sd and "<" not in sd:
            controls.state_dir_field.value = sd
            self._on_state_dir_change(sd)

        dd = payload.get("downloads_dir")
        if isinstance(dd, str) and dd and "[REDACTED_" not in dd and "<" not in dd:
            controls.downloads_dir_field.value = dd
            self._on_downloads_dir_change(dd)

        lvl = payload.get("log_level")
        if isinstance(lvl, str):
            controls.log_level_dropdown.value = lvl
            self._on_log_level_change(lvl)

        if "auto_compaction" in payload:
            ac = bool(payload["auto_compaction"])
            controls.auto_compaction_switch.value = ac
            self._on_auto_compaction_update(ac)

        tb = payload.get("target_backend")
        if isinstance(tb, str):
            controls.target_backend_dropdown.value = tb
            self._on_target_backend_update(tb)

        ep = payload.get("target_endpoint")
        if isinstance(ep, str) and "[REDACTED_" not in ep:
            self.state.target_endpoint = ep

    def _import_config_file(self, controls: _SettingsControls) -> None:
        in_path = Path(
            (controls.config_path_field.value or "").strip()
            or str(self.state.downloads_dir / "config_overrides.json")
        ).expanduser()
        payload = json.loads(in_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            msg = "Imported configuration JSON must be an object."
            raise TypeError(msg)
        self._apply_imported_payload(payload, controls)
        self._settings_status_message = f"Imported configuration overrides from {in_path}"
        controls.settings_status.value = self._settings_status_message
        self.update_page()

    def _build_settings_overrides_tab(self) -> ft.Control:
        controls = _SettingsControls(
            max_words_field=ft.TextField(
                label="Maximum Words Cap (max_words)",
                value=str(self._get_config_val("max_words", self.state.max_words)),
            ),
            state_dir_field=ft.TextField(
                label="State Directory (state_dir)",
                value=str(self._get_config_val("state_dir", self.state.state_dir)),
            ),
            downloads_dir_field=ft.TextField(
                label="Downloads Directory (downloads_dir)",
                value=str(self._get_config_val("downloads_dir", self.state.downloads_dir)),
            ),
            log_level_dropdown=ft.Dropdown(
                label="Log Level",
                value=str(self._get_config_val("log_level", self.state.log_level)),
                options=[
                    ft.dropdown.Option("DEBUG"),
                    ft.dropdown.Option("INFO"),
                    ft.dropdown.Option("WARNING"),
                    ft.dropdown.Option("ERROR"),
                ],
            ),
            auto_compaction_switch=ft.Switch(
                label="Auto Compaction",
                value=bool(self._get_config_val("auto_compaction", self.state.auto_compaction)),
            ),
            target_backend_dropdown=ft.Dropdown(
                label="Target Backend",
                value=str(self._get_config_val("target_backend", self.state.target_backend)),
                options=[
                    ft.dropdown.Option("NotebookLM"),
                    ft.dropdown.Option("AnythingLLM"),
                    ft.dropdown.Option("LocalRAG"),
                    ft.dropdown.Option("Obsidian"),
                ],
            ),
            config_path_field=ft.TextField(
                label="Config Export/Import Path",
                value=str(self.state.downloads_dir / "config_overrides.json"),
                expand=True,
            ),
            settings_status=ft.Text(self._settings_status_message, italic=True),
        )

        controls.max_words_field.on_change = lambda e: (
            self._apply_max_words(controls.max_words_field, str(getattr(e.control, "value", ""))),
            self.update_page(),
        )
        controls.state_dir_field.on_change = lambda e: self._on_state_dir_change(
            str(getattr(e.control, "value", "") or "")
        )
        controls.downloads_dir_field.on_change = lambda e: self._on_downloads_dir_change(
            str(getattr(e.control, "value", "") or "")
        )
        controls.log_level_dropdown.on_select = lambda e: self._on_log_level_select(
            controls.log_level_dropdown, e
        )
        controls.auto_compaction_switch.on_change = lambda e: self._on_auto_compaction_event(
            controls.auto_compaction_switch, e
        )
        controls.target_backend_dropdown.on_select = lambda e: self._on_target_backend_select(
            controls.target_backend_dropdown, e
        )

        def _on_reset(_e: Any) -> None:  # noqa: ANN401
            self._on_reset_defaults()
            controls.max_words_field.value = str(self.state.max_words)
            controls.max_words_field.error = None
            controls.state_dir_field.value = str(self.state.state_dir)
            controls.downloads_dir_field.value = str(self.state.downloads_dir)
            controls.log_level_dropdown.value = self.state.log_level
            controls.auto_compaction_switch.value = self.state.auto_compaction
            controls.target_backend_dropdown.value = self.state.target_backend
            self._settings_status_message = "Configuration reset to defaults."
            controls.settings_status.value = self._settings_status_message
            self.update_page()

        def _on_export(_e: Any) -> None:  # noqa: ANN401
            try:
                self._export_scrubbed_config(controls)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.settings_status)
                self._settings_status_message = str(controls.settings_status.value or "")

        def _on_import(_e: Any) -> None:  # noqa: ANN401
            try:
                self._import_config_file(controls)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.settings_status)
                self._settings_status_message = str(controls.settings_status.value or "")

        return ft.Column(
            controls=[
                controls.max_words_field,
                controls.state_dir_field,
                controls.downloads_dir_field,
                controls.log_level_dropdown,
                controls.auto_compaction_switch,
                controls.target_backend_dropdown,
                ft.Row(
                    controls=[
                        controls.config_path_field,
                        ft.OutlinedButton(
                            "Browse Import Config",
                            icon=ft.Icons.UPLOAD_FILE,
                            on_click=lambda _e: self._open_file_picker(
                                controls.config_path_field,
                                "Select Config JSON to Import",
                                allowed_extensions=["json"],
                                status_text=controls.settings_status,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Browse Export Config",
                            icon=ft.Icons.SAVE_ALT,
                            on_click=lambda _e: self._open_save_file_picker(
                                controls.config_path_field,
                                "Select Config Export Path",
                                file_name="config_overrides.json",
                                allowed_extensions=["json"],
                                status_text=controls.settings_status,
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Reset to Defaults",
                            icon=ft.Icons.RESTORE,
                            on_click=_on_reset,
                        ),
                        ft.OutlinedButton(
                            "Export Config JSON",
                            icon=ft.Icons.UPLOAD_FILE,
                            on_click=_on_export,
                        ),
                        ft.OutlinedButton(
                            "Import Config JSON",
                            icon=ft.Icons.DOWNLOAD,
                            on_click=_on_import,
                        ),
                    ],
                    spacing=10,
                ),
                controls.settings_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_state_dir_change(self, val: str) -> None:
        if val.strip():
            self.state.sync_state_dir(val)
        self._set_app_config_override("state_dir", val)

    def _on_downloads_dir_change(self, val: str) -> None:
        if val.strip():
            self.state.downloads_dir = Path(val).expanduser()
        self._set_app_config_override("downloads_dir", val)

    def _on_log_level_change(self, level: str) -> None:
        self.state.log_level = level
        self._set_app_config_override("log_level", level)

    def _on_log_level_select(self, dropdown: ft.Dropdown, e: Any) -> None:  # noqa: ANN401
        level = str(getattr(e, "data", None) or dropdown.value or "INFO")
        dropdown.value = level
        self._on_log_level_change(level)

    def _on_auto_compaction_update(self, enabled: bool) -> None:  # noqa: FBT001
        self.state.auto_compaction = enabled
        self._set_app_config_override("auto_compaction", enabled)

    def _on_auto_compaction_event(self, switch: ft.Switch, e: Any) -> None:  # noqa: ANN401
        enabled = bool(getattr(e.control, "value", switch.value))
        switch.value = enabled
        self._on_auto_compaction_update(enabled)
        self.update_page()

    def _on_target_backend_update(self, backend: str) -> None:
        self.state.target_backend = backend
        self._set_app_config_override("target_backend", backend)

    def _on_target_backend_select(self, dropdown: ft.Dropdown, e: Any) -> None:  # noqa: ANN401
        backend = str(getattr(e, "data", None) or dropdown.value or "NotebookLM")
        dropdown.value = backend
        self._on_target_backend_update(backend)

    def _on_reset_defaults(self) -> None:
        overrides = getattr(self.app, "_config_overrides", None)
        defaults = getattr(self.app, "_config_defaults", None)
        if isinstance(overrides, dict):
            overrides.clear()
            if isinstance(defaults, dict):
                sync_fn = getattr(self.app, "_sync_override_to_workspace_state", None)
                if callable(sync_fn):
                    for key, default_val in defaults.items():
                        sync_fn(key, default_val)
        elif hasattr(self.app, "reset_config_to_defaults"):
            self.app.reset_config_to_defaults()

        default_map = defaults if isinstance(defaults, dict) else {}
        self.state.max_words = int(default_map.get("max_words", 500_000))
        self.state.state_dir = Path(
            str(default_map.get("state_dir", "~/.notebookbridge/state"))
        ).expanduser()
        self.state.downloads_dir = Path(
            str(default_map.get("downloads_dir", "~/.notebookbridge/downloads"))
        ).expanduser()
        self.state.log_level = str(default_map.get("log_level", "INFO"))
        self.state.auto_compaction = bool(default_map.get("auto_compaction", True))
        self.state.target_backend = str(default_map.get("target_backend", "NotebookLM"))

    def _ensure_url_launcher(self, page: ft.Page | None) -> ft.UrlLauncher | None:
        if page is None:
            return None
        services = getattr(page, "services", None)
        if isinstance(services, list):
            existing = next((svc for svc in services if isinstance(svc, ft.UrlLauncher)), None)
            if existing is not None:
                return existing
        context_page_var = cast("ContextVar[ft.Page | None]", _context_page)
        token = context_page_var.set(page)
        try:
            launcher = ft.UrlLauncher()
        finally:
            context_page_var.reset(token)
        if isinstance(services, list) and launcher not in services:
            services.append(launcher)
        return launcher

    def _run_session_health_action(
        self,
        endpoint_field: ft.TextField,
        user_dir_field: ft.TextField,
        session_health_text: ft.Text,
        diag_status: ft.Text,
    ) -> None:
        endpoint = (endpoint_field.value or "").strip() or "https://notebooklm.google.com"
        user_dir = (user_dir_field.value or "").strip() or "~/.config/notebooklm/playwright"

        def _run_check() -> ValidationResult:
            return PreflightValidator().check_session_health(
                endpoint=endpoint,
                user_data_dir=user_dir,
                timeout=0.5,
            )

        def _on_complete(res: ValidationResult) -> None:
            session_health_text.value = (
                f"Session valid={res.is_valid} | "
                f"status_code={res.metrics.get('status_code')} | "
                f"latency_ms={res.metrics.get('latency_ms')} | "
                f"redirected={res.metrics.get('redirected')}"
            )
            diag_status.value = (
                "Session health OK."
                if res.is_valid
                else f"Session health warning: {'; '.join(res.errors)}"
            )
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, diag_status)

        self.coordinator.run_background_task(
            _run_check,
            page=getattr(self.app, "_page", None),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _run_authenticate_action(
        self,
        user_dir_field: ft.TextField,
        session_health_text: ft.Text,
        diag_status: ft.Text,
    ) -> None:
        configured_profile = getattr(self.state, "auth_profile_dir", "").strip()
        raw_dir = (user_dir_field.value or "").strip() or configured_profile
        if not raw_dir:
            raw_dir = str(resolve_default_playwright_profile_dir())

        headless = bool(getattr(self.state, "auth_headless", False))
        timeout_seconds = int(getattr(self.state, "auth_timeout_seconds", 300))
        timeout_ms = timeout_seconds * 1000

        page = getattr(self.app, "_page", None)
        if self.coordinator.is_page_loop_running(page):
            diag_status.value = "Launching NotebookLM authentication browser..."
            self.update_page()

        def _run_auth() -> bool:
            gateway_mod = importlib.import_module("notebookbridge.adapters.playwright_gateway")
            gateway = gateway_mod.PlaywrightNotebookLMGateway(
                user_data_dir=raw_dir,
                headless=headless,
            )
            try:
                return bool(gateway.authenticate(timeout_ms=timeout_ms))
            finally:
                close_fn = getattr(gateway, "close", None)
                if callable(close_fn):
                    close_fn()

        def _on_auth_complete(ok: bool) -> None:  # noqa: FBT001
            resolved = Path(raw_dir).expanduser()
            session_health_text.value = f"Session authenticated={ok} | user_data_dir={resolved}"
            diag_status.value = (
                f"NotebookLM authentication completed for {resolved}."
                if ok
                else f"NotebookLM authentication did not complete for {resolved}."
            )
            self.update_page()

        self.coordinator.run_background_task(
            _run_auth,
            page=page,
            on_complete=_on_auth_complete,
            on_error=lambda exc: self.record_error(exc, diag_status),
        )

    def _build_help_controls(
        self,
        diag_status: ft.Text,
    ) -> tuple[ft.Dropdown, ft.Row]:
        topic_dropdown = ft.Dropdown(
            label="Help Topic",
            value=HelpTopic.PREFLIGHT_HEALTH.name,
            options=[ft.dropdown.Option(topic.name) for topic in HelpTopic],
        )

        def _on_topic_select(e: Any) -> None:  # noqa: ANN401
            selected = getattr(e, "data", None) or topic_dropdown.value
            if selected:
                topic_dropdown.value = str(selected)

        topic_dropdown.on_select = _on_topic_select

        def _get_help_linker() -> HelpLinker:
            opener = getattr(self.app, "_browser_opener", None)
            return HelpLinker(browser_opener=opener if callable(opener) else None)

        def _on_show_help(_e: Any) -> None:  # noqa: ANN401
            topic_name = str(topic_dropdown.value or HelpTopic.PREFLIGHT_HEALTH.name)
            help_md = _get_help_linker().get_help_markdown(topic_name)
            active_page = getattr(self.app, "_page", None)
            if active_page is not None:
                dlg = ft.AlertDialog(
                    title=ft.Text(f"Help: {topic_name}"),
                    content=ft.Text(help_md[:800]),
                    actions=[ft.TextButton("Close", on_click=lambda _ev: active_page.pop_dialog())],
                )
                active_page.show_dialog(dlg)
            else:
                diag_status.value = help_md[:120]
                self.update_page()

        def _on_open_help_browser(_e: Any) -> None:  # noqa: ANN401
            linker = _get_help_linker()
            topic_name = str(topic_dropdown.value or HelpTopic.PREFLIGHT_HEALTH.name)
            url = linker.get_documentation_url(topic_name)
            active_page = getattr(self.app, "_page", None)
            launcher = self._ensure_url_launcher(active_page)
            if (
                active_page is not None
                and launcher is not None
                and self.coordinator.is_page_loop_running(active_page)
            ):
                active_page.run_task(launcher.launch_url, url)
                diag_status.value = f"Launched help URL: {url}"
            else:
                linker.open_help_in_browser(topic_name)
                diag_status.value = f"Opened help URL: {url}"
            self.update_page()

        buttons = ft.Row(
            controls=[
                ft.TextButton("View Help", icon=ft.Icons.HELP_OUTLINE, on_click=_on_show_help),
                ft.OutlinedButton(
                    "Open Help in Browser",
                    icon=ft.Icons.OPEN_IN_BROWSER,
                    on_click=_on_open_help_browser,
                ),
            ],
            spacing=10,
        )
        return topic_dropdown, buttons

    def _build_preflight_diagnostics_tab(self) -> ft.Control:  # noqa: C901
        self._ensure_url_launcher(getattr(self.app, "_page", None))

        err = self.state.last_error
        error_banner_text = ft.Text(
            f"{err.title}: {err.user_guidance} ({err.technical_summary})"
            if err is not None
            else "No active errors.",
            weight=ft.FontWeight.BOLD,
        )
        diag_status = ft.Text(err.title if err else "Diagnostics ready.", italic=True)
        session_endpoint_field = ft.TextField(
            label="Session Health Endpoint",
            value="https://notebooklm.google.com",
        )
        session_dir_field = ft.TextField(
            label="Playwright User Data Dir",
            value=self.state.auth_profile_dir,
            hint_text=str(resolve_default_playwright_profile_dir()),
            expand=True,
        )
        auth_timeout_field = ft.TextField(
            label="Auth Timeout Seconds",
            value=str(self.state.auth_timeout_seconds),
        )
        auth_headless_chk = ft.Checkbox(
            label="Headless Authentication",
            value=self.state.auth_headless,
        )

        def _on_auth_timeout_change(e: Any) -> None:  # noqa: ANN401
            with suppress(ValueError):
                self.state.auth_timeout_seconds = int(e.control.value or "300")

        def _on_auth_headless_change(e: Any) -> None:  # noqa: ANN401
            self.state.auth_headless = bool(e.control.value)

        def _on_session_dir_change(e: Any) -> None:  # noqa: ANN401
            self.state.auth_profile_dir = (e.control.value or "").strip()

        auth_timeout_field.on_change = _on_auth_timeout_change
        auth_headless_chk.on_change = _on_auth_headless_change
        session_dir_field.on_change = _on_session_dir_change

        session_health_text = ft.Text("Session health: Not checked yet.", italic=True)
        bug_report_preview = ft.Text("", selectable=True)
        topic_dropdown, help_buttons = self._build_help_controls(diag_status)

        def _on_preflight(_e: Any) -> None:  # noqa: ANN401
            try:
                res = PreflightValidator().check_environment_health(
                    path=self.state.state_dir,
                    min_disk_gb=0.001,
                )
                diag_status.value = (
                    f"Preflight OK (free={res.metrics.get('free_disk_gb')} GB)"
                    if res.is_valid
                    else f"Preflight Errors: {'; '.join(res.errors)}"
                )
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, diag_status)

        def _on_export_complete(out_zip: Path) -> None:
            diag_status.value = f"Exported diagnostics bundle: {out_zip}"
            self.update_page()

        def _on_export_diag(_e: Any) -> None:  # noqa: ANN401
            def _run_export() -> Path:
                log_path = self.state.state_dir / "errors.log"
                if log_path.exists():
                    out_zip = self.state.downloads_dir / "diagnostics.zip"
                    return DiagnosticExporter().export_bundle(
                        output_zip_path=out_zip,
                        log_file_path=log_path,
                    )
                return export_diagnostics_gui_action(self.state.downloads_dir)

            self.coordinator.run_background_task(
                _run_export,
                page=getattr(self.app, "_page", None),
                on_complete=_on_export_complete,
                on_error=lambda exc: self.record_error(exc, diag_status),
            )

        def _on_bug_report(_e: Any) -> None:  # noqa: ANN401
            reporter = GitHubBugReporter()
            current_err = self.state.last_error
            msg = current_err.technical_summary if current_err else "Manual bug report from GUI"
            tb = current_err.traceback_text if current_err else ""
            body = reporter.generate_report_markdown(msg, tb)
            url = reporter.build_github_issue_url(
                title=current_err.title if current_err else "NotebookBridge GUI Issue",
                body=body,
            )
            bug_report_preview.value = f"Issue URL: {url}\n\n{body[:500]}"
            diag_status.value = f"GitHub Issue URL ready: {url[:80]}..."
            self.update_page()

        return ft.Column(
            controls=[
                error_banner_text,
                ft.Divider(),
                session_endpoint_field,
                ft.Row(
                    controls=[session_dir_field, auth_timeout_field, auth_headless_chk],
                    wrap=True,
                ),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Run Preflight Check",
                            icon=ft.Icons.HEALTH_AND_SAFETY,
                            on_click=_on_preflight,
                        ),
                        ft.FilledButton(
                            "Authenticate NotebookLM",
                            icon=ft.Icons.LOGIN,
                            on_click=lambda _e: self._run_authenticate_action(
                                session_dir_field,
                                session_health_text,
                                diag_status,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Check Session Health",
                            icon=ft.Icons.VERIFIED_USER,
                            on_click=lambda _e: self._run_session_health_action(
                                session_endpoint_field,
                                session_dir_field,
                                session_health_text,
                                diag_status,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Export Diagnostics Bundle",
                            icon=ft.Icons.ARCHIVE,
                            on_click=_on_export_diag,
                        ),
                        ft.OutlinedButton(
                            "Report Bug on GitHub",
                            icon=ft.Icons.BUG_REPORT,
                            on_click=_on_bug_report,
                        ),
                    ],
                    spacing=10,
                    wrap=True,
                ),
                session_health_text,
                bug_report_preview,
                ft.Divider(),
                topic_dropdown,
                help_buttons,
                diag_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )
