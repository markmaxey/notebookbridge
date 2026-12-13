"""State, Settings & Diagnostics workspace builder."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.pipeline import build_target_provider
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.validation import PreflightValidator, ValidationResult
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii

if TYPE_CHECKING:
    from collections.abc import Callable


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


class StateDiagnosticsWorkspace(BaseWorkspace):
    """Workspace 6: State Inspector, Settings & Overrides, and Preflight & Diagnostics."""

    workspace_name = WorkspaceName.STATE_SETTINGS_DIAGNOSTICS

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

    def _build_retry_handler(self) -> Any:  # noqa: ANN401
        custom_handler = getattr(self.app, "_retry_handler", None)
        if callable(custom_handler):
            return custom_handler

        backend_norm = self.state.target_backend.strip().lower()
        has_gateway = getattr(self.app, "_target_gateway", None) is not None
        has_local_target = backend_norm == "obsidian" or (
            backend_norm in ("localrag", "anythingllm") and bool(self.state.target_endpoint.strip())
        )
        if not (has_gateway or has_local_target):
            return None

        def _provider_retry(source_id: str) -> str:
            provider = build_target_provider(
                self.state.target_backend,
                base_url=self.state.target_endpoint,
                api_key=self.state.target_api_key,
                vault_dir=self.state.downloads_dir / "obsidian_vault",
                gateway=getattr(self.app, "_target_gateway", None),
            )
            notebook_id = provider.ensure_notebook_exists(
                f"NotebookBridge {self.state.target_backend}"
            )
            doc = next(
                (d for d in self.state.extracted_documents if d.id == source_id),
                SourceDocument(
                    id=source_id,
                    title=source_id,
                    content=source_id,
                    metadata=ContextMetadata(title=source_id, is_local=True),
                ),
            )
            return provider.upload_document(notebook_id, doc)

        return _provider_retry

    @staticmethod
    def _render_inspector_rows(
        inspector: SourceInspectorDashboard,
        controls: _InspectorControls,
        on_retry_single: Callable[[str], None],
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
            rows.append(
                ft.Row(
                    controls=[
                        ft.Text(row_text, expand=True),
                        ft.TextButton(
                            "Retry",
                            tooltip=f"Retry {vm.source_id}",
                            on_click=lambda _e, sid=vm.source_id: on_retry_single(sid),
                        ),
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
    ) -> ft.Row:
        def _on_retry_failed(_e: Any) -> None:  # noqa: ANN401
            retried = inspector.batch_retry_failed()
            refresh_fn()
            controls.inspector_status.value = f"Retried {retried} pending/failed state entry(ies)."
            self.update_page()

        def _on_export_history(_e: Any) -> None:  # noqa: ANN401
            try:
                raw_path = (controls.history_path_field.value or "").strip()
                out_path = Path(
                    raw_path or str(self.state.downloads_dir / "sync_history.json")
                ).expanduser()
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(inspector.export_sync_history_json(), encoding="utf-8")
                controls.inspector_status.value = f"Exported sync history JSON to {out_path}"
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.inspector_status)

        def _on_refresh_state(_e: Any) -> None:  # noqa: ANN401
            try:
                loaded = state_repo.load()
                self.state.ingestion_state = loaded
                inspector.load_state(loaded)
                refresh_fn()
                controls.inspector_status.value = "Reloaded state.json from disk."
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.inspector_status)

        return ft.Row(
            controls=[
                ft.FilledButton(
                    "Retry Failed Entries",
                    icon=ft.Icons.REFRESH,
                    on_click=_on_retry_failed,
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

    def _build_state_inspector_tab(self) -> ft.Control:
        state_file = self.state.state_dir / "state.json"
        state_repo = AtomicJsonStateRepository(state_file)
        if state_file.exists() and not self.state.ingestion_state.entries:
            self.state.ingestion_state = state_repo.load()

        inspector = SourceInspectorDashboard(
            state=self.state.ingestion_state,
            retry_handler=self._build_retry_handler(),
            state_repo=state_repo,
        )
        for doc in self.state.extracted_documents:
            inspector.set_source_content(doc.id, doc.content)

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
            ),
            entries_column=ft.Column(spacing=6),
            inspector_status=ft.Text("State repository synchronized.", italic=True),
        )

        def _refresh_view() -> None:
            self._render_inspector_rows(inspector, controls, _on_retry_single)

        def _on_retry_single(source_id: str) -> None:
            ok = inspector.retry_sync_entry(source_id)
            _refresh_view()
            controls.inspector_status.value = (
                f"Retried entry '{source_id}' successfully."
                if ok
                else f"Retry failed for entry '{source_id}'."
            )
            self.update_page()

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

        actions_row = self._build_inspector_actions(inspector, state_repo, controls, _refresh_view)

        return ft.Column(
            controls=[
                controls.summary_text,
                ft.Row(controls=[controls.filter_dropdown, controls.search_field], spacing=10),
                controls.history_path_field,
                actions_row,
                controls.inspector_status,
                ft.Divider(),
                controls.entries_column,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _get_config_val(self, key: str, default: Any) -> Any:  # noqa: ANN401
        if hasattr(self.app, "get_config_value"):
            val = self.app.get_config_value(key)
            if val is not None:
                return val
        return default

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
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("max_words", parsed)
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
        controls.settings_status.value = f"Exported PII-scrubbed config to {out_path}"
        self.update_page()

    def _apply_imported_payload(
        self,
        payload: dict[str, Any],
        controls: _SettingsControls,
    ) -> None:
        if "max_words" in payload and self._apply_max_words(
            controls.max_words_field, str(payload["max_words"])
        ):
            controls.max_words_field.value = str(self.state.max_words)

        sd = payload.get("state_dir")
        if isinstance(sd, str) and sd and "[REDACTED_" not in sd:
            controls.state_dir_field.value = sd
            self._on_state_dir_change(sd)

        dd = payload.get("downloads_dir")
        if isinstance(dd, str) and dd and "[REDACTED_" not in dd:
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
        controls.settings_status.value = f"Imported configuration overrides from {in_path}"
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
            ),
            settings_status=ft.Text("Settings synchronized.", italic=True),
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
            controls.settings_status.value = "Configuration reset to defaults."
            self.update_page()

        def _on_export(_e: Any) -> None:  # noqa: ANN401
            try:
                self._export_scrubbed_config(controls)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.settings_status)

        def _on_import(_e: Any) -> None:  # noqa: ANN401
            try:
                self._import_config_file(controls)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, controls.settings_status)

        return ft.Column(
            controls=[
                controls.max_words_field,
                controls.state_dir_field,
                controls.downloads_dir_field,
                controls.log_level_dropdown,
                controls.auto_compaction_switch,
                controls.target_backend_dropdown,
                controls.config_path_field,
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
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("state_dir", val)

    def _on_downloads_dir_change(self, val: str) -> None:
        if val.strip():
            self.state.downloads_dir = Path(val).expanduser()
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("downloads_dir", val)

    def _on_log_level_change(self, level: str) -> None:
        self.state.log_level = level
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("log_level", level)

    def _on_log_level_select(self, dropdown: ft.Dropdown, e: Any) -> None:  # noqa: ANN401
        level = str(getattr(e, "data", None) or dropdown.value or "INFO")
        dropdown.value = level
        self._on_log_level_change(level)

    def _on_auto_compaction_update(self, enabled: bool) -> None:  # noqa: FBT001
        self.state.auto_compaction = enabled
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("auto_compaction", enabled)

    def _on_auto_compaction_event(self, switch: ft.Switch, e: Any) -> None:  # noqa: ANN401
        enabled = bool(getattr(e.control, "value", switch.value))
        switch.value = enabled
        self._on_auto_compaction_update(enabled)
        self.update_page()

    def _on_target_backend_update(self, backend: str) -> None:
        self.state.target_backend = backend
        if hasattr(self.app, "update_config_override"):
            self.app.update_config_override("target_backend", backend)

    def _on_target_backend_select(self, dropdown: ft.Dropdown, e: Any) -> None:  # noqa: ANN401
        backend = str(getattr(e, "data", None) or dropdown.value or "NotebookLM")
        dropdown.value = backend
        self._on_target_backend_update(backend)

    def _on_reset_defaults(self) -> None:
        if hasattr(self.app, "reset_config_to_defaults"):
            self.app.reset_config_to_defaults()
        self.state.max_words = 500_000
        self.state.log_level = "INFO"
        self.state.auto_compaction = True
        self.state.target_backend = "NotebookLM"

    def _ensure_url_launcher(self, page: ft.Page | None) -> ft.UrlLauncher | None:
        if page is None:
            return None
        existing = next((svc for svc in page.services if isinstance(svc, ft.UrlLauncher)), None)
        if existing is not None:
            return existing
        launcher = ft.UrlLauncher()
        page.services.append(launcher)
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

    def _build_preflight_diagnostics_tab(self) -> ft.Control:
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
            value="~/.config/notebooklm/playwright",
        )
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
                session_dir_field,
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Run Preflight Check",
                            icon=ft.Icons.HEALTH_AND_SAFETY,
                            on_click=_on_preflight,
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
