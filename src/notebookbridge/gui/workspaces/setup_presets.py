"""Setup & Presets workspace builder."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import flet as ft

from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from notebookbridge.gui.bookmark_wizard import (
    VisualSetupWizard,
    VisualStep,
)
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.wizard import WizardConfiguration, WizardStep
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.presets.library import PresetLibrary

_BACKEND_CANONICAL_NAMES: dict[str, str] = {
    "notebooklm": "NotebookLM",
    "anythingllm": "AnythingLLM",
    "localrag": "LocalRAG",
    "obsidian": "Obsidian",
}


class SetupPresetsWorkspace(BaseWorkspace):
    """Workspace 1: Setup Wizard, Bookmarks & Presets, and Team Vault & Accounts."""

    workspace_name = WorkspaceName.SETUP_PRESETS

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self._wizard = VisualSetupWizard()
        self.last_wizard_config: WizardConfiguration | None = None
        self._wizard_status_message: str = ""
        self._pending_state_dir: str | None = None
        self._pending_downloads_dir: str | None = None

        self._bookmark_path_value: str = ""

        self._presets = PresetLibrary()
        self._virality: Any = None
        preset_names = self._presets.list_presets()
        self._selected_preset: str = preset_names[0] if preset_names else ""
        self._preset_status_message: str = f"Active Preset: {self._selected_preset}"
        self._share_url: str = ""
        self._share_badge: str = ""
        self._import_share_url_value: str = ""
        self._preset_dropdown_ref: ft.Dropdown | None = None

        self._vault: Any = None
        self.last_vault_envelope: dict[str, Any] | None = None
        self.last_decrypted_vault_payload: dict[str, Any] | None = None
        self.last_vault_rbac: dict[str, Any] | None = None
        self._vault_path_value: str = ""
        self._vault_passphrase_value: str = ""
        self._vault_owner_value: str = "team-owner@example.com"
        self._vault_role_value: str = "editor"
        self._vault_read_only: bool = False

        self._cloud_sync = CloudSyncGateway()
        self._account_alias_value: str = "default"
        self._account_display_value: str = "Default Profile"
        self._cloud_target_value: str = ""
        self._cloud_sync_enabled: bool = False
        self._vault_status_message: str = "No encrypted vault bundle loaded."

    @property
    def wizard(self) -> VisualSetupWizard:
        """Return the VisualSetupWizard (SetupWizardController) instance."""
        return self._wizard

    @property
    def cloud_sync(self) -> CloudSyncGateway:
        """Return the CloudSyncGateway multi-account profile manager."""
        return self._cloud_sync

    def _sync_app_override(self, key: str, value: Any) -> None:  # noqa: ANN401
        updater = getattr(self.app, "update_config_override", None)
        if callable(updater):
            updater(key, value)
        else:
            self.update_page()

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Setup & Presets."""
        self._ensure_file_picker()
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Setup Wizard", self._build_setup_wizard_tab()),
                        ("Bookmarks & Presets", self._build_bookmarks_presets_tab()),
                        ("Team Vault & Accounts", self._build_vault_accounts_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _build_setup_wizard_tab(self) -> ft.Control:  # noqa: C901, PLR0915
        step_label = ft.Text(
            f"Wizard Step: {self._wizard.current_visual_step.name} "
            f"({int(self._wizard.progress_percent)}%)",
            weight=ft.FontWeight.W_600,
        )
        instructions_text = ft.Text(self._wizard.get_step_instructions(), italic=True)
        status_text = ft.Text(
            self._wizard_status_message
            or f"Active paths: state={self.state.state_dir}, downloads={self.state.downloads_dir}",
            italic=True,
        )

        def _on_name_change(e: Any) -> None:  # noqa: ANN401
            self._wizard.name = str(getattr(e.control, "value", "") or "")

        def _on_email_change(e: Any) -> None:  # noqa: ANN401
            self._wizard.primary_email = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        def _on_state_dir_change(e: Any) -> None:  # noqa: ANN401
            self._pending_state_dir = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        def _on_downloads_dir_change(e: Any) -> None:  # noqa: ANN401
            self._pending_downloads_dir = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        name_field = ft.TextField(
            label="Profile Name",
            value=self._wizard.name,
            on_change=_on_name_change,
        )
        email_field = ft.TextField(
            label="Primary Email",
            value=self._wizard.primary_email,
            on_change=_on_email_change,
        )
        state_dir_field = ft.TextField(
            label="State Directory",
            value=self._pending_state_dir or str(self.state.state_dir),
            on_change=_on_state_dir_change,
            expand=True,
        )
        downloads_dir_field = ft.TextField(
            label="Downloads Directory",
            value=self._pending_downloads_dir or str(self.state.downloads_dir),
            on_change=_on_downloads_dir_change,
            expand=True,
        )

        def _sync_fields_to_wizard() -> tuple[Path, Path]:
            new_state = Path(state_dir_field.value or str(self.state.state_dir)).expanduser()
            new_dl = Path(downloads_dir_field.value or str(self.state.downloads_dir)).expanduser()
            self._wizard.update_config(
                name=name_field.value or "User",
                primary_email=email_field.value or "",
                state_dir=new_state,
                downloads_dir=new_dl,
            )
            return new_state, new_dl

        def _clear_errors() -> None:
            name_field.error = None
            email_field.error = None
            state_dir_field.error = None
            downloads_dir_field.error = None

        def _refresh_step_labels() -> None:
            step_label.value = (
                f"Wizard Step: {self._wizard.current_visual_step.name} "
                f"({int(self._wizard.progress_percent)}%)"
            )
            instructions_text.value = self._wizard.get_step_instructions()

        def _apply_step_validation_error(err_msg: str) -> None:
            if self._wizard.current_step == WizardStep.ACCOUNT_CREDENTIALS:
                email_field.error = err_msg
            elif self._wizard.current_step == WizardStep.STATE_STORAGE:
                if "Download" in err_msg:
                    downloads_dir_field.error = err_msg
                else:
                    state_dir_field.error = err_msg
            self._wizard_status_message = err_msg
            status_text.value = err_msg
            self.update_page()

        def _on_prev_step(_e: Any) -> None:  # noqa: ANN401
            _clear_errors()
            self._wizard.previous_visual_step()
            _refresh_step_labels()
            self._wizard_status_message = f"Returned to {self._wizard.current_visual_step.name}"
            status_text.value = self._wizard_status_message
            self.update_page()

        def _on_next_step(_e: Any) -> None:  # noqa: ANN401
            _clear_errors()
            new_state, new_dl = _sync_fields_to_wizard()
            if not self._wizard.advance_visual_step():
                _apply_step_validation_error(
                    self._wizard.last_validation_error or "Step validation failed."
                )
                return

            _refresh_step_labels()
            self._wizard_status_message = (
                f"Advanced to {self._wizard.current_visual_step.name} "
                f"({int(self._wizard.progress_percent)}%)"
            )
            status_text.value = self._wizard_status_message
            if self._wizard.current_visual_step == VisualStep.COMPLETE:
                self._pending_state_dir = None
                self._pending_downloads_dir = None
                self.state.sync_state_dir(new_state)
                self.state.downloads_dir = new_dl
                self._sync_app_override("state_dir", str(new_state))
            else:
                self.update_page()

        def _on_complete_setup(_e: Any) -> None:  # noqa: ANN401
            try:
                _clear_errors()
                new_state, new_dl = _sync_fields_to_wizard()
                for step in (
                    WizardStep.ACCOUNT_CREDENTIALS,
                    WizardStep.STATE_STORAGE,
                    WizardStep.HEALTH_PREFLIGHT,
                ):
                    self._wizard.current_step = step
                    valid, err_msg = self._wizard.validate_current_step()
                    if not valid:
                        _apply_step_validation_error(err_msg)
                        self._wizard.sync_base_step()
                        return

                cfg = self._wizard.complete_visual_setup()
                self.last_wizard_config = cfg
                self.state.active_profile = cfg.profile
                resolved_state = cfg.state_dir or new_state
                resolved_dl = cfg.downloads_dir or new_dl
                self._pending_state_dir = None
                self._pending_downloads_dir = None
                self.state.sync_state_dir(resolved_state)
                self.state.downloads_dir = resolved_dl
                _refresh_step_labels()
                email_lbl = cfg.profile.primary_email if cfg.profile else "Anonymous User"
                self._wizard_status_message = (
                    f"Setup complete for {email_lbl} "
                    f"(state={resolved_state}, downloads={resolved_dl})"
                )
                status_text.value = self._wizard_status_message
                self._sync_app_override("state_dir", str(resolved_state))
            except Exception as exc:  # noqa: BLE001
                self._wizard.sync_base_step()
                self.record_error(exc, status_text)

        def _on_apply_paths(_e: Any) -> None:  # noqa: ANN401
            try:
                _clear_errors()
                new_state, new_dl = _sync_fields_to_wizard()
                self._wizard.current_step = WizardStep.STATE_STORAGE
                valid, err_msg = self._wizard.validate_current_step()
                if not valid:
                    _apply_step_validation_error(err_msg)
                    self._wizard.sync_base_step()
                    return
                self._wizard.sync_base_step()
                self._pending_state_dir = None
                self._pending_downloads_dir = None
                self.state.sync_state_dir(new_state)
                self.state.downloads_dir = new_dl
                self._wizard_status_message = f"Synced workspace paths to {self.state.state_dir}"
                status_text.value = self._wizard_status_message
                self._sync_app_override("state_dir", str(self.state.state_dir))
            except Exception as exc:  # noqa: BLE001
                self._wizard.sync_base_step()
                self.record_error(exc, status_text)

        def _on_zero_pii(_e: Any) -> None:  # noqa: ANN401
            try:
                _clear_errors()
                target_dir = Path(state_dir_field.value or str(self.state.state_dir)).expanduser()
                dl_dir = Path(
                    downloads_dir_field.value or str(self.state.downloads_dir)
                ).expanduser()
                cfg = self._wizard.generate_zero_pii_config(target_dir=target_dir)
                self._wizard.update_config(downloads_dir=dl_dir)
                cfg.downloads_dir = dl_dir
                self._wizard.current_visual_step = VisualStep.COMPLETE
                self._wizard.sync_base_step()
                self.last_wizard_config = cfg
                self.state.active_profile = cfg.profile
                self._pending_state_dir = None
                self._pending_downloads_dir = None
                self.state.sync_state_dir(cfg.state_dir or target_dir)
                self.state.downloads_dir = dl_dir
                name_field.value = cfg.profile.name if cfg.profile else ""
                email_field.value = cfg.profile.primary_email if cfg.profile else ""
                _refresh_step_labels()
                email_lbl = cfg.profile.primary_email if cfg.profile else "Anonymous User"
                self._wizard_status_message = (
                    f"Zero-PII profile active ({email_lbl}) — 100% complete"
                )
                status_text.value = self._wizard_status_message
                self._sync_app_override("state_dir", str(self.state.state_dir))
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)

        return ft.Column(
            controls=[
                step_label,
                instructions_text,
                name_field,
                email_field,
                ft.Row(
                    controls=[
                        state_dir_field,
                        ft.OutlinedButton(
                            "Browse State Dir",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._open_directory_picker(
                                state_dir_field,
                                "Select State Directory",
                                status_text=status_text,
                                on_picked=lambda picked: setattr(
                                    self, "_pending_state_dir", picked
                                ),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        downloads_dir_field,
                        ft.OutlinedButton(
                            "Browse Downloads Dir",
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=lambda _e: self._open_directory_picker(
                                downloads_dir_field,
                                "Select Downloads Directory",
                                status_text=status_text,
                                on_picked=lambda picked: setattr(
                                    self, "_pending_downloads_dir", picked
                                ),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Back",
                            icon=ft.Icons.ARROW_BACK,
                            on_click=_on_prev_step,
                        ),
                        ft.FilledButton(
                            "Next",
                            icon=ft.Icons.ARROW_FORWARD,
                            on_click=_on_next_step,
                        ),
                        ft.FilledButton(
                            "Complete Setup",
                            icon=ft.Icons.CHECK_CIRCLE,
                            on_click=_on_complete_setup,
                        ),
                        ft.OutlinedButton(
                            "Apply Setup Paths",
                            icon=ft.Icons.SAVE,
                            on_click=_on_apply_paths,
                        ),
                        ft.OutlinedButton(
                            "1-Click Zero-PII Config",
                            icon=ft.Icons.PRIVACY_TIP,
                            on_click=_on_zero_pii,
                        ),
                    ],
                    wrap=True,
                    spacing=10,
                ),
                status_text,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _build_bookmarks_presets_tab(self) -> ft.Control:
        preset_names = self._presets.list_presets()
        preset_status = ft.Text(self._preset_status_message, italic=True)

        def _on_bookmark_path_change(e: Any) -> None:  # noqa: ANN401
            self._bookmark_path_value = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        bookmark_path_field = ft.TextField(
            label="Bookmark File Path (HTML or JSON)",
            value=self._bookmark_path_value,
            on_change=_on_bookmark_path_change,
            expand=True,
        )
        share_url_field = ft.TextField(
            label="Shareable Preset URL",
            value=self._share_url,
            read_only=True,
        )
        badge_snippet_field = ft.TextField(
            label="Markdown Badge Snippet",
            value=self._share_badge,
            read_only=True,
            multiline=True,
        )

        preset_dropdown = ft.Dropdown(
            label="Pipeline Preset Template",
            value=self._selected_preset,
            options=[ft.dropdown.Option(name) for name in preset_names],
            on_select=lambda e: self._on_preset_selected(
                str(getattr(e, "data", None) or getattr(e.control, "value", "") or ""),
                preset_status,
            ),
        )
        self._preset_dropdown_ref = preset_dropdown

        import_btn = ft.FilledButton(
            "Queue Bookmark File",
            icon=ft.Icons.BOOKMARK_ADD,
            on_click=lambda _e: self._on_queue_bookmark_path(
                bookmark_path_field,
                preset_status,
            ),
        )
        share_btn = ft.OutlinedButton(
            "Generate Share Link",
            icon=ft.Icons.SHARE,
            on_click=lambda _e: self._on_generate_share_link(
                preset_dropdown,
                share_url_field,
                badge_snippet_field,
                preset_status,
            ),
        )

        def _on_import_url_change(e: Any) -> None:  # noqa: ANN401
            self._import_share_url_value = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        import_share_url_field = ft.TextField(
            label="Import Shared Preset URL",
            value=self._import_share_url_value,
            on_change=_on_import_url_change,
            expand=True,
        )
        import_share_btn = ft.OutlinedButton(
            "Import Share Link",
            icon=ft.Icons.LINK,
            on_click=lambda _e: self._on_import_share_link(
                import_share_url_field,
                preset_dropdown,
                preset_status,
            ),
        )

        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        bookmark_path_field,
                        ft.OutlinedButton(
                            "Browse Bookmark File",
                            icon=ft.Icons.UPLOAD_FILE,
                            on_click=lambda _e: self._open_file_picker(
                                bookmark_path_field,
                                "Select Bookmark Export (HTML or JSON)",
                                allowed_extensions=["html", "htm", "json"],
                                status_text=preset_status,
                                on_picked=lambda picked: setattr(
                                    self, "_bookmark_path_value", picked
                                ),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                import_btn,
                ft.Divider(),
                preset_dropdown,
                share_btn,
                share_url_field,
                badge_snippet_field,
                ft.Row(
                    controls=[import_share_url_field, import_share_btn],
                    spacing=8,
                ),
                preset_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_import_share_link(
        self,
        url_field: ft.TextField,
        preset_dropdown: ft.Dropdown,
        status_text: ft.Text,
    ) -> None:
        raw_url = str(url_field.value or "").strip()
        self._import_share_url_value = raw_url
        if not raw_url:
            err_exc = ValueError("Enter a shared preset URL to import.")
            url_field.error = str(err_exc)
            self.record_error(err_exc, status_text)
            return
        if self._virality is None:
            err_exc = RuntimeError("Preset share links are no longer supported.")
            url_field.error = str(err_exc)
            self.record_error(err_exc, status_text)
            return

        try:
            url_field.error = None
            decoded = self._virality.decode_share_link(raw_url)
            preset_name = str(decoded.get("name") or "").strip()
        except Exception as exc:  # noqa: BLE001
            url_field.error = str(exc)
            self.record_error(exc, status_text)
            return

        if not preset_name:
            err_exc = ValueError("Decoded share link preset is missing a 'name' field.")
            url_field.error = str(err_exc)
            self.record_error(err_exc, status_text)
            return

        self._presets.register_preset(preset_name, decoded)
        self._selected_preset = preset_name
        preset_dropdown.options = [
            ft.dropdown.Option(name) for name in self._presets.list_presets()
        ]
        preset_dropdown.value = preset_name

        raw_backend = str(
            decoded.get("target_provider") or decoded.get("target_backend") or "NotebookLM"
        )
        backend = _BACKEND_CANONICAL_NAMES.get(raw_backend.strip().lower(), raw_backend)
        self.state.target_backend = backend
        self._preset_status_message = f"Imported shared preset '{preset_name}' (target={backend})."
        status_text.value = self._preset_status_message
        self._sync_app_override("target_backend", backend)

    def _on_preset_selected(self, name: str, status_text: ft.Text) -> None:
        if not name:
            return
        try:
            preset = self._presets.get_preset(name)
            self._selected_preset = name
            raw_backend = str(preset.get("target_provider", "NotebookLM"))
            backend = _BACKEND_CANONICAL_NAMES.get(raw_backend.strip().lower(), raw_backend)
            self.state.target_backend = backend
            self._preset_status_message = f"Preset '{name}': {preset.get('description', '')}"
            status_text.value = self._preset_status_message
            self._sync_app_override("target_backend", backend)
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, status_text)

    def _on_generate_share_link(
        self,
        preset_dropdown: ft.Dropdown,
        share_url_field: ft.TextField,
        badge_snippet_field: ft.TextField,
        status_text: ft.Text,
    ) -> None:
        preset_name = str(preset_dropdown.value or self._selected_preset or "").strip()
        if not preset_name:
            status_text.value = "Select a preset before generating a share link."
            self.update_page()
            return
        if self._virality is None:
            status_text.value = "Preset share links are no longer supported."
            self.update_page()
            return

        try:
            preset = self._presets.get_preset(preset_name)
            share_url = self._virality.generate_share_link(preset_name, preset)
            snippets = self._virality.generate_social_share_snippet(preset_name, share_url)
            self._share_url = share_url
            self._share_badge = snippets["badge"]
            share_url_field.value = share_url
            badge_snippet_field.value = snippets["badge"]
            self._preset_status_message = (
                f"Generated share link & Markdown badge for '{preset_name}'."
            )
            status_text.value = self._preset_status_message
            self.update_page()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, status_text)

    def _on_queue_bookmark_path(
        self,
        bookmark_path_field: ft.TextField,
        status_text: ft.Text,
    ) -> None:
        cleaned = str(bookmark_path_field.value or "").strip()
        self._bookmark_path_value = cleaned
        if not cleaned:
            bookmark_path_field.error = "Enter a bookmark file path (.html or .json)."
            status_text.value = "Enter a bookmark file path to queue."
            self.update_page()
            return

        path = Path(cleaned).expanduser()
        if not path.is_file():
            bookmark_path_field.error = f"Bookmark file not found: {path}"
            status_text.value = f"Bookmark file not found: {path}"
            self.update_page()
            return

        try:
            bookmark_path_field.error = None
            content = path.read_text(encoding="utf-8")
            stripped = content.lstrip()
            is_json = path.suffix.lower() == ".json" or stripped.startswith(("{", "["))
            parsed = (
                self._wizard.import_json_bookmarks(content)
                if is_json
                else self._wizard.import_html_bookmarks(content)
            )

            http_bookmarks = [
                {**bm, "url": str(bm.get("url", "")).strip()}
                for bm in parsed
                if str(bm.get("url", "")).strip().startswith(("http://", "https://"))
            ]
            candidates = [
                {
                    "id": f"bm_{hashlib.sha256(bm['url'].encode('utf-8')).hexdigest()[:12]}",
                    "title": bm.get("title") or bm["url"],
                    "file_type": "web",
                    "word_count": 0,
                    "selected": True,
                    "is_mock": False,
                    "path_or_url": bm["url"],
                    "folder": bm.get("folder", "Bookmarks"),
                }
                for bm in http_bookmarks
            ]
            added = self.state.merge_candidates(candidates)
            self._wizard.queue_imported_bookmarks()
            skipped = len(http_bookmarks) - added
            self._preset_status_message = (
                f"Imported {len(http_bookmarks)} bookmark(s) from {path.name}; "
                f"queued {added} new candidate source(s) (skipped {skipped} duplicate(s))."
            )
            status_text.value = self._preset_status_message
            self.update_page()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, status_text)

    def _build_vault_accounts_tab(self) -> ft.Control:  # noqa: C901, PLR0915
        vault_status = ft.Text(self._vault_status_message, italic=True)

        def _on_vault_path_change(e: Any) -> None:  # noqa: ANN401
            self._vault_path_value = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        def _on_passphrase_change(e: Any) -> None:  # noqa: ANN401
            self._vault_passphrase_value = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        def _on_owner_change(e: Any) -> None:  # noqa: ANN401
            self._vault_owner_value = str(getattr(e.control, "value", "") or "")

        def _on_role_select(e: Any) -> None:  # noqa: ANN401
            selected = str(
                getattr(e, "data", None) or getattr(e.control, "value", "editor") or "editor"
            )
            self._vault_role_value = selected

        def _on_read_only_change(e: Any) -> None:  # noqa: ANN401
            self._vault_read_only = bool(getattr(e.control, "value", False))

        vault_path_field = ft.TextField(
            label="Vault File Path",
            value=self._vault_path_value,
            on_change=_on_vault_path_change,
            expand=True,
        )
        passphrase_field = ft.TextField(
            label="Team Vault Passphrase",
            value=self._vault_passphrase_value,
            password=True,
            can_reveal_password=True,
            on_change=_on_passphrase_change,
        )
        vault_owner_field = ft.TextField(
            label="Vault Owner",
            value=self._vault_owner_value,
            on_change=_on_owner_change,
        )
        role_dropdown = ft.Dropdown(
            label="RBAC Role",
            value=self._vault_role_value,
            options=[
                ft.dropdown.Option("viewer"),
                ft.dropdown.Option("editor"),
                ft.dropdown.Option("admin"),
            ],
            on_select=_on_role_select,
        )
        read_only_cb = ft.Checkbox(
            label="Read-Only Vault",
            value=self._vault_read_only,
            on_change=_on_read_only_change,
        )

        def _on_export_vault(_e: Any) -> None:  # noqa: ANN401
            if self._vault is None:
                self._vault_status_message = "Encrypted vault bundles are no longer supported."
                vault_status.value = self._vault_status_message
                self.update_page()
                return
            raw_path = str(vault_path_field.value or "").strip()
            passphrase = str(passphrase_field.value or "")
            if not raw_path:
                vault_path_field.error = "Enter a vault file path to export."
                self.update_page()
                return
            if not passphrase:
                passphrase_field.error = "Enter a vault passphrase."
                self.update_page()
                return

            try:
                vault_path_field.error = None
                passphrase_field.error = None
                preset_name = self._selected_preset or "academic_research"
                payload = self._presets.get_preset(preset_name)
                payload["target_backend"] = self.state.target_backend
                payload["max_words"] = self.state.max_words
                owner = str(vault_owner_field.value or "team-owner@example.com").strip()
                role = str(role_dropdown.value or "editor").strip()
                read_only = bool(read_only_cb.value)

                out_path = self._vault.export_vault_file(
                    file_path=Path(raw_path).expanduser(),
                    payload=payload,
                    passphrase=passphrase,
                    owner=owner,
                    roles=[role],
                    read_only=read_only,
                )
                self.last_vault_envelope = json.loads(out_path.read_text(encoding="utf-8"))
                self._vault_status_message = (
                    f"Exported encrypted vault '{out_path.name}' "
                    f"(owner={owner}, role={role}, read_only={read_only})."
                )
                vault_status.value = self._vault_status_message
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, vault_status)

        def _on_import_vault(_e: Any) -> None:  # noqa: ANN401
            if self._vault is None:
                self._vault_status_message = "Encrypted vault bundles are no longer supported."
                vault_status.value = self._vault_status_message
                self.update_page()
                return
            raw_path = str(vault_path_field.value or "").strip()
            passphrase = str(passphrase_field.value or "")
            if not raw_path:
                vault_path_field.error = "Enter a vault file path to import."
                self.update_page()
                return
            if not passphrase:
                passphrase_field.error = "Enter the vault passphrase."
                self.update_page()
                return

            path = Path(raw_path).expanduser()
            if not path.is_file():
                vault_path_field.error = f"Vault file not found: {path}"
                self.update_page()
                return

            self.last_decrypted_vault_payload = None
            try:
                vault_path_field.error = None
                passphrase_field.error = None
                envelope: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
                rbac = self._vault.extract_rbac_envelope(envelope)
                owner = str(vault_owner_field.value or "").strip()
                role = str(role_dropdown.value or "viewer").strip()

                decrypted = self._vault.import_vault_file(
                    file_path=path,
                    passphrase=passphrase,
                    user=owner or "member",
                    user_roles=[role],
                    required_action="read",
                )
                self.last_vault_envelope = envelope
                self.last_decrypted_vault_payload = decrypted
                self.last_vault_rbac = rbac
                if "name" in decrypted:
                    preset_name = str(decrypted["name"])
                    self._presets.register_preset(preset_name, decrypted)
                    self._selected_preset = preset_name
                    if self._preset_dropdown_ref is not None:
                        self._preset_dropdown_ref.options = [
                            ft.dropdown.Option(name) for name in self._presets.list_presets()
                        ]
                        self._preset_dropdown_ref.value = preset_name
                self._vault_status_message = (
                    f"Decrypted vault '{path.name}' "
                    f"(preset={decrypted.get('name', 'custom')}, roles={rbac.get('roles', [])})."
                )
                vault_status.value = self._vault_status_message
                if "target_backend" in decrypted:
                    self._sync_app_override("target_backend", str(decrypted["target_backend"]))
                else:
                    self.update_page()
            except (ValueError, PermissionError) as exc:
                passphrase_field.error = str(exc)
                self.record_error(exc, vault_status)
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, vault_status)

        def _on_alias_change(e: Any) -> None:  # noqa: ANN401
            self._account_alias_value = str(getattr(e.control, "value", "") or "")
            e.control.error = None

        def _on_display_change(e: Any) -> None:  # noqa: ANN401
            self._account_display_value = str(getattr(e.control, "value", "") or "")

        def _on_cloud_target_change(e: Any) -> None:  # noqa: ANN401
            self._cloud_target_value = str(getattr(e.control, "value", "") or "")

        def _on_cloud_sync_toggle(e: Any) -> None:  # noqa: ANN401
            self._cloud_sync_enabled = bool(getattr(e.control, "value", False))

        account_field = ft.TextField(
            label="Account Profile Alias",
            value=self._account_alias_value,
            on_change=_on_alias_change,
        )
        account_display_field = ft.TextField(
            label="Account Display Name",
            value=self._account_display_value,
            on_change=_on_display_change,
        )
        cloud_target_field = ft.TextField(
            label="Cloud Sync Target Directory (Optional)",
            value=self._cloud_target_value,
            on_change=_on_cloud_target_change,
        )
        cloud_sync_switch = ft.Switch(
            label="Enable Opt-In Cloud Archive Sync",
            value=self._cloud_sync_enabled,
            on_change=_on_cloud_sync_toggle,
        )

        registered_profiles = self._cloud_sync.list_profiles()
        active_id = (
            self._cloud_sync.active_profile.account_id
            if self._cloud_sync.active_profile is not None
            else (registered_profiles[0].account_id if registered_profiles else None)
        )
        profile_dropdown = ft.Dropdown(
            label="Registered Profiles",
            value=active_id,
            options=[ft.dropdown.Option(p.account_id) for p in registered_profiles],
        )

        def _sync_profile_dropdown(selected_id: str | None = None) -> None:
            profiles = self._cloud_sync.list_profiles()
            profile_dropdown.options = [ft.dropdown.Option(p.account_id) for p in profiles]
            if selected_id is not None:
                profile_dropdown.value = selected_id
            elif self._cloud_sync.active_profile is not None:
                profile_dropdown.value = self._cloud_sync.active_profile.account_id

        def _apply_active_profile_fields(active: AccountProfile) -> None:
            self._account_alias_value = active.account_id
            self._account_display_value = active.display_name
            self._cloud_target_value = (
                str(active.cloud_target_dir) if active.cloud_target_dir is not None else ""
            )
            self._cloud_sync_enabled = bool(active.sync_enabled)
            account_field.value = self._account_alias_value
            account_display_field.value = self._account_display_value
            cloud_target_field.value = self._cloud_target_value
            cloud_sync_switch.value = self._cloud_sync_enabled

        def _ensure_profile_registered(alias: str) -> AccountProfile:
            existing_ids = {p.account_id for p in self._cloud_sync.list_profiles()}
            if alias not in existing_ids:
                cloud_dir_raw = str(cloud_target_field.value or "").strip()
                profile = AccountProfile(
                    account_id=alias,
                    display_name=str(account_display_field.value or alias).strip() or alias,
                    archive_dir=self.state.state_dir / "accounts" / alias,
                    cloud_target_dir=Path(cloud_dir_raw).expanduser() if cloud_dir_raw else None,
                    sync_enabled=bool(cloud_sync_switch.value),
                )
                self._cloud_sync.register_profile(profile)
            return self._cloud_sync.get_profile(alias)

        def _on_register_profile(_e: Any) -> None:  # noqa: ANN401
            alias = str(account_field.value or "").strip()
            if not alias:
                account_field.error = "Enter an account profile alias."
                self.update_page()
                return
            account_field.error = None
            cloud_dir_raw = str(cloud_target_field.value or "").strip()
            profile = AccountProfile(
                account_id=alias,
                display_name=str(account_display_field.value or alias).strip() or alias,
                archive_dir=self.state.state_dir / "accounts" / alias,
                cloud_target_dir=Path(cloud_dir_raw).expanduser() if cloud_dir_raw else None,
                sync_enabled=bool(cloud_sync_switch.value),
            )
            self._cloud_sync.register_profile(profile)
            _sync_profile_dropdown(
                self._cloud_sync.active_profile.account_id
                if self._cloud_sync.active_profile is not None
                else alias
            )
            self._vault_status_message = (
                f"Registered profile '{alias}' ({len(self._cloud_sync.list_profiles())} total)."
            )
            vault_status.value = self._vault_status_message
            self.update_page()

        def _on_switch_account(_e: Any) -> None:  # noqa: ANN401
            alias = str(account_field.value or profile_dropdown.value or "default").strip()
            if not alias:
                alias = "default"
            _ensure_profile_registered(alias)
            active = self._cloud_sync.switch_active_profile(alias)
            _apply_active_profile_fields(active)
            _sync_profile_dropdown(active.account_id)
            self._vault_status_message = (
                f"Active profile set to '{active.account_id}' (role={role_dropdown.value})."
            )
            vault_status.value = self._vault_status_message
            self.update_page()

        def _on_profile_dropdown_select(e: Any) -> None:  # noqa: ANN401
            selected = str(
                getattr(e, "data", None) or getattr(e.control, "value", "") or ""
            ).strip()
            if not selected:
                return
            active = self._cloud_sync.switch_active_profile(selected)
            _apply_active_profile_fields(active)
            self._vault_status_message = f"Switched active profile to '{active.account_id}'."
            vault_status.value = self._vault_status_message
            self.update_page()

        profile_dropdown.on_select = _on_profile_dropdown_select

        def _on_sync_cloud(_e: Any) -> None:  # noqa: ANN401
            active = self._cloud_sync.active_profile
            if active is None:
                vault_status.value = "Register or activate an account profile first."
                self.update_page()
                return
            try:
                result = self._cloud_sync.sync_archive_to_cloud(active.account_id)
                self._vault_status_message = (
                    f"Cloud sync ({active.account_id}): status={result.status}, "
                    f"files={len(result.synced_files)}."
                )
                vault_status.value = self._vault_status_message
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, vault_status)

        return ft.Column(
            controls=[
                ft.Text("Encrypted Team Vault (RBAC)", weight=ft.FontWeight.BOLD),
                ft.Row(
                    controls=[
                        vault_path_field,
                        ft.OutlinedButton(
                            "Browse Vault File",
                            icon=ft.Icons.LOCK_OPEN,
                            on_click=lambda _e: self._open_file_picker(
                                vault_path_field,
                                "Select Encrypted Vault File",
                                allowed_extensions=["json", "vault"],
                                status_text=vault_status,
                                on_picked=lambda picked: setattr(self, "_vault_path_value", picked),
                            ),
                        ),
                    ],
                    spacing=8,
                ),
                passphrase_field,
                vault_owner_field,
                role_dropdown,
                read_only_cb,
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Export Encrypted Vault",
                            icon=ft.Icons.ENHANCED_ENCRYPTION,
                            on_click=_on_export_vault,
                        ),
                        ft.OutlinedButton(
                            "Import Encrypted Vault",
                            icon=ft.Icons.KEY,
                            on_click=_on_import_vault,
                        ),
                    ],
                    wrap=True,
                    spacing=10,
                ),
                ft.Divider(),
                ft.Text("Multi-Account Profiles & Cloud Sync", weight=ft.FontWeight.BOLD),
                account_field,
                account_display_field,
                cloud_target_field,
                cloud_sync_switch,
                profile_dropdown,
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Register Account Profile",
                            icon=ft.Icons.PERSON_ADD,
                            on_click=_on_register_profile,
                        ),
                        ft.FilledButton(
                            "Activate Account Profile",
                            icon=ft.Icons.SWITCH_ACCOUNT,
                            on_click=_on_switch_account,
                        ),
                        ft.OutlinedButton(
                            "Sync Archive to Cloud",
                            icon=ft.Icons.CLOUD_UPLOAD,
                            on_click=_on_sync_cloud,
                        ),
                    ],
                    wrap=True,
                    spacing=10,
                ),
                vault_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )
