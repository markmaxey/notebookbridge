"""Process & Targets workspace builder."""

from __future__ import annotations

from typing import Any

import flet as ft

from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.consolidation import ConsolidationMode


class ProcessTargetsWorkspace(BaseWorkspace):
    """Workspace 3: Clean, Prune & Cluster, Compact & Merge, and Targets & Webhooks."""

    workspace_name = WorkspaceName.PROCESS_TARGETS

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Process & Targets."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Clean, Prune & Cluster", self._build_clean_prune_tab()),
                        ("Compact & Merge", self._build_compact_merge_tab()),
                        ("Targets & Webhooks", self._build_targets_webhooks_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _build_clean_prune_tab(self) -> ft.Control:
        status_text = ft.Text(
            f"Consolidation Mode: {self.state.consolidation_mode.value}",
            italic=True,
        )
        boilerplate_chk = ft.Checkbox(label="Enable Boilerplate Filter", value=True)
        force_prune_chk = ft.Checkbox(
            label="Force Prune (override ContentLossGuardrail)",
            value=False,
        )
        mode_dropdown = ft.Dropdown(
            label="Consolidation Mode",
            value=self.state.consolidation_mode.value,
            options=[
                ft.dropdown.Option(ConsolidationMode.FULL_SYNC.value),
                ft.dropdown.Option(ConsolidationMode.CONSOLIDATE_ONLY.value),
                ft.dropdown.Option(ConsolidationMode.FILL_CAPACITY.value),
            ],
            on_select=lambda e: self._on_mode_change(
                getattr(e, "data", None) or e.control.value or "",
                status_text,
            ),
        )
        return ft.Column(
            controls=[
                boilerplate_chk,
                force_prune_chk,
                mode_dropdown,
                status_text,
            ],
            spacing=12,
            expand=True,
        )

    def _on_mode_change(self, mode_val: str, status_text: ft.Text) -> None:
        try:
            self.state.consolidation_mode = ConsolidationMode(mode_val)
            status_text.value = f"Consolidation Mode: {self.state.consolidation_mode.value}"
            self.update_page()
        except ValueError as exc:
            self.record_error(exc, status_text)

    def _build_compact_merge_tab(self) -> ft.Control:
        notebook_field = ft.TextField(label="Target Notebook Title", value="NotebookBridge Default")
        dry_run_chk = ft.Checkbox(label="Dry-Run Preview Only", value=True)
        compaction_status = ft.Text("Compaction & merge preview ready.", italic=True)
        return ft.Column(
            controls=[
                notebook_field,
                dry_run_chk,
                ft.FilledButton(
                    "Preview Compaction",
                    icon=ft.Icons.COMPRESS,
                    on_click=lambda _e: self._on_preview_compaction(
                        notebook_field.value or "",
                        dry_run=bool(dry_run_chk.value),
                        status_text=compaction_status,
                    ),
                ),
                compaction_status,
            ],
            spacing=12,
            expand=True,
        )

    def _on_preview_compaction(
        self,
        notebook_title: str,
        *,
        dry_run: bool,
        status_text: ft.Text,
    ) -> None:
        bundle_count = len(self.state.consolidated_bundles)
        status_text.value = (
            f"Compaction preview for '{notebook_title}' (dry_run={dry_run}): "
            f"{bundle_count} consolidated bundle(s)."
        )
        self.update_page()

    def _build_targets_webhooks_tab(self) -> ft.Control:
        target_status = ft.Text(f"Active Target Backend: {self.state.target_backend}", italic=True)
        backend_dropdown = ft.Dropdown(
            label="Target Backend",
            value=self.state.target_backend,
            options=[
                ft.dropdown.Option("NotebookLM"),
                ft.dropdown.Option("AnythingLLM"),
                ft.dropdown.Option("LocalRAG"),
                ft.dropdown.Option("Obsidian"),
            ],
            on_select=lambda e: self._on_backend_change(
                getattr(e, "data", None) or e.control.value or "NotebookLM",
                target_status,
            ),
        )
        endpoint_field = ft.TextField(
            label="Target Endpoint URL",
            value=self.state.target_endpoint,
            on_change=lambda e: setattr(self.state, "target_endpoint", e.control.value or ""),
        )
        api_key_field = ft.TextField(
            label="Target API Key",
            value=self.state.target_api_key,
            password=True,
            can_reveal_password=True,
            on_change=lambda e: setattr(self.state, "target_api_key", e.control.value or ""),
        )
        webhook_url_field = ft.TextField(label="Webhook Relay Endpoint URL", value="")

        def _on_execute_sync(_e: Any) -> None:  # noqa: ANN401
            try:
                summary = self.coordinator.run_ingestion(
                    self.state,
                    target_gateway=getattr(self.app, "_target_gateway", None),
                )
                target_status.value = (
                    f"Sync {summary['status']}: {summary['bundles_count']} bundle(s) processed."
                )
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, target_status)

        return ft.Column(
            controls=[
                backend_dropdown,
                endpoint_field,
                api_key_field,
                webhook_url_field,
                ft.FilledButton(
                    "Execute Sync Pipeline",
                    icon=ft.Icons.SYNC,
                    on_click=_on_execute_sync,
                ),
                target_status,
            ],
            spacing=12,
            expand=True,
        )

    def _on_backend_change(self, backend: str, status_text: ft.Text) -> None:
        self.state.target_backend = backend
        status_text.value = f"Active Target Backend: {backend}"
        self.update_page()
