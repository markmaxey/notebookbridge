"""Audio Studio workspace builder."""

from __future__ import annotations

from typing import Any

import flet as ft

from notebookbridge.domain.audio_studio import PodcastHostProfile
from notebookbridge.gui.pipeline import (
    UnconfiguredAudioDownloadGateway,
    UnconfiguredAudioGateway,
)
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.audio_downloader import AudioDownloaderService
from notebookbridge.services.audio_studio_service import AudioStudioService


class AudioStudioWorkspace(BaseWorkspace):
    """Workspace 4: Studio Generator and Citation Lineage."""

    workspace_name = WorkspaceName.AUDIO_STUDIO

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Audio Studio."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Studio Generator", self._build_studio_generator_tab()),
                        ("Citation Lineage", self._build_citation_lineage_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _build_studio_generator_tab(self) -> ft.Control:
        studio_status = ft.Text(
            "Configure PodcastHostProfile and generate Audio Overview.",
            italic=True,
        )
        notebook_id_field = ft.TextField(label="Notebook ID", value="default")
        focus_prompt_field = ft.TextField(
            label="Host Focus Prompt",
            value="Summarize key findings and tradeoffs.",
        )
        tone_dropdown = ft.Dropdown(
            label="Host Tone",
            value="conversational",
            options=[
                ft.dropdown.Option("conversational"),
                ft.dropdown.Option("analytical"),
                ft.dropdown.Option("deep_dive"),
            ],
        )

        def _on_generate(_e: Any) -> None:  # noqa: ANN401
            try:
                gateway = getattr(self.app, "_audio_gateway", None) or UnconfiguredAudioGateway()
                service = AudioStudioService(gateway=gateway)
                profile = PodcastHostProfile(
                    focus_prompt=focus_prompt_field.value or "",
                    tone=tone_dropdown.value or "conversational",
                )
                handle = service.generate_overview(notebook_id_field.value or "", profile)
                dl_gateway = (
                    getattr(self.app, "_audio_download_gateway", None)
                    or UnconfiguredAudioDownloadGateway()
                )
                dl_service = AudioDownloaderService(gateway=dl_gateway)
                artifact = dl_service.download(handle, self.state.downloads_dir)
                self.state.audio_artifacts.append(artifact)
                studio_status.value = f"Audio artifact ready: {artifact.audio_path}"
                self.update_page()
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, studio_status)

        return ft.Column(
            controls=[
                notebook_id_field,
                focus_prompt_field,
                tone_dropdown,
                ft.FilledButton(
                    "Generate Audio Overview",
                    icon=ft.Icons.GRAPHIC_EQ,
                    on_click=_on_generate,
                ),
                studio_status,
            ],
            spacing=12,
            expand=True,
        )

    def _build_citation_lineage_tab(self) -> ft.Control:
        lineage_status = ft.Text(
            f"Extracted Documents Tracked: {len(self.state.extracted_documents)}",
            italic=True,
        )
        return ft.Column(
            controls=[
                ft.Text("Source-to-Transcript Citation Lineage", weight=ft.FontWeight.BOLD),
                lineage_status,
            ],
            spacing=12,
            expand=True,
        )
