"""Setup & Presets workspace builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import flet as ft

from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.wizard import SetupWizardController
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.presets.library import PresetLibrary


class SetupPresetsWorkspace(BaseWorkspace):
    """Workspace 1: Setup Wizard, Bookmarks & Presets, and Team Vault & Accounts."""

    workspace_name = WorkspaceName.SETUP_PRESETS

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self._wizard = SetupWizardController()
        self._presets = PresetLibrary()

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Setup & Presets."""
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

    def _build_setup_wizard_tab(self) -> ft.Control:
        status_text = ft.Text(
            f"Wizard Step: {self._wizard.current_step.name}",
            italic=True,
        )
        name_field = ft.TextField(label="Profile Name", value=self._wizard.name)
        email_field = ft.TextField(label="Primary Email", value=self._wizard.primary_email)
        state_dir_field = ft.TextField(
            label="State Directory",
            value=str(self.state.state_dir),
        )
        downloads_dir_field = ft.TextField(
            label="Downloads Directory",
            value=str(self.state.downloads_dir),
        )

        def _on_apply_paths(_e: Any) -> None:  # noqa: ANN401
            try:
                new_state = Path(state_dir_field.value or str(self.state.state_dir)).expanduser()
                new_dl = Path(
                    downloads_dir_field.value or str(self.state.downloads_dir)
                ).expanduser()
                self.state.sync_state_dir(new_state)
                self.state.downloads_dir = new_dl
                self._wizard.update_config(
                    name=name_field.value or "User",
                    primary_email=email_field.value or "",
                    state_dir=new_state,
                    downloads_dir=new_dl,
                )
                status_text.value = f"Synced workspace paths to {new_state}"
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)

        def _on_zero_pii(_e: Any) -> None:  # noqa: ANN401
            try:
                target_dir = Path(state_dir_field.value or str(self.state.state_dir)).expanduser()
                cfg = self._wizard.generate_zero_pii_config(target_dir=target_dir)
                self.state.active_profile = cfg.profile
                self.state.sync_state_dir(cfg.state_dir or target_dir)
                self.state.downloads_dir = cfg.downloads_dir or target_dir
                name_field.value = cfg.profile.name
                email_field.value = cfg.profile.primary_email
                status_text.value = (
                    f"Zero-PII profile active ({cfg.profile.primary_email}) — 100% complete"
                )
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, status_text)

        return ft.Column(
            controls=[
                name_field,
                email_field,
                state_dir_field,
                downloads_dir_field,
                ft.Row(
                    controls=[
                        ft.FilledButton(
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
        selected_preset = preset_names[0] if preset_names else ""
        preset_status = ft.Text(f"Active Preset: {selected_preset}", italic=True)
        bookmark_path_field = ft.TextField(
            label="Bookmark File Path (HTML or JSON)",
            value="",
        )
        preset_dropdown = ft.Dropdown(
            label="Pipeline Preset Template",
            value=selected_preset,
            options=[ft.dropdown.Option(name) for name in preset_names],
            on_select=lambda e: self._on_preset_selected(
                getattr(e, "data", None) or e.control.value or "",
                preset_status,
            ),
        )
        import_btn = ft.FilledButton(
            "Queue Bookmark File",
            icon=ft.Icons.BOOKMARK_ADD,
            on_click=lambda _e: self._on_queue_bookmark_path(
                bookmark_path_field.value or "",
                preset_status,
            ),
        )
        return ft.Column(
            controls=[
                bookmark_path_field,
                import_btn,
                ft.Divider(),
                preset_dropdown,
                preset_status,
            ],
            spacing=12,
            expand=True,
        )

    def _on_preset_selected(self, name: str, status_text: ft.Text) -> None:
        if not name:
            return
        try:
            preset = self._presets.get_preset(name)
            backend = str(preset.get("target_provider", "NotebookLM"))
            self.state.target_backend = backend
            status_text.value = f"Preset '{name}': {preset.get('description', '')}"
            self.update_page()
        except Exception as exc:  # noqa: BLE001
            self.record_error(exc, status_text)

    def _on_queue_bookmark_path(self, raw_path: str, status_text: ft.Text) -> None:
        cleaned = raw_path.strip()
        if not cleaned:
            status_text.value = "Enter a bookmark file path to queue."
            self.update_page()
            return
        added = self.state.merge_candidates(
            [
                {
                    "id": f"bookmark_{Path(cleaned).name}",
                    "title": Path(cleaned).name,
                    "file_type": "web",
                    "word_count": 0,
                    "selected": True,
                    "path_or_url": cleaned,
                }
            ]
        )
        status_text.value = f"Queued {added} candidate item(s) from {cleaned}."
        self.update_page()

    def _build_vault_accounts_tab(self) -> ft.Control:
        vault_status = ft.Text("No encrypted vault bundle loaded.", italic=True)
        passphrase_field = ft.TextField(
            label="Team Vault Passphrase",
            password=True,
            can_reveal_password=True,
        )
        role_dropdown = ft.Dropdown(
            label="RBAC Role",
            value="editor",
            options=[
                ft.dropdown.Option("viewer"),
                ft.dropdown.Option("editor"),
                ft.dropdown.Option("admin"),
            ],
        )
        account_field = ft.TextField(label="Account Profile Alias", value="default")

        def _on_switch_account(_e: Any) -> None:  # noqa: ANN401
            alias = (account_field.value or "default").strip()
            vault_status.value = (
                f"Active profile alias set to '{alias}' (role={role_dropdown.value})."
            )
            self.update_page()

        return ft.Column(
            controls=[
                passphrase_field,
                role_dropdown,
                account_field,
                ft.FilledButton(
                    "Activate Account Profile",
                    icon=ft.Icons.SWITCH_ACCOUNT,
                    on_click=_on_switch_account,
                ),
                vault_status,
            ],
            spacing=12,
            expand=True,
        )
