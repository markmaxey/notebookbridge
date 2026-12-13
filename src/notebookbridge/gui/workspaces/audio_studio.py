"""Audio Studio workspace builder."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.domain.audio_studio import AudioDownloadArtifact, PodcastHostProfile
from notebookbridge.gui.pipeline import (
    UnconfiguredAudioDownloadGateway,
    UnconfiguredAudioGateway,
)
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.audio_downloader import AudioDownloaderService
from notebookbridge.services.audio_studio_service import AudioStudioService
from notebookbridge.services.citation_service import CitationVerificationService

if TYPE_CHECKING:
    from notebookbridge.domain.citation_lineage import SourceLineageGraph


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

    @staticmethod
    def _parse_optional_positive_int(field: ft.TextField) -> tuple[bool, int | None]:
        raw = (field.value or "").strip()
        if not raw:
            field.error = None
            return True, None
        try:
            parsed = int(raw)
        except ValueError:
            field.error = "Enter a positive integer (> 0)."
            return False, None
        if parsed <= 0:
            field.error = "Enter a positive integer (> 0)."
            return False, None
        field.error = None
        return True, parsed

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

        def _on_tone_select(e: Any) -> None:  # noqa: ANN401
            selected = getattr(e, "data", None) or getattr(tone_dropdown, "value", None)
            if selected:
                tone_dropdown.value = str(selected)

        tone_dropdown.on_select = _on_tone_select

        target_length_field = ft.TextField(label="Target Length (minutes)", value="10")
        target_length_field.on_change = lambda _e: (
            self._parse_optional_positive_int(target_length_field),
            self.update_page(),
        )
        language_field = ft.TextField(label="Language", value="en")
        artifact_list_col = ft.Column(spacing=4)

        def _render_artifacts() -> None:
            artifact_list_col.controls = [
                ft.Text(
                    f"[{art.artifact_id}] audio={art.audio_path} | "
                    f"transcript={art.transcript_path} | "
                    f"size={art.file_size_bytes}B | segments={len(art.transcript_segments)}"
                )
                for art in self.state.audio_artifacts
            ]

        _render_artifacts()

        def _on_generate(_e: Any) -> None:  # noqa: ANN401
            ok, parsed_length = self._parse_optional_positive_int(target_length_field)
            if not ok:
                studio_status.value = "Fix Target Length (minutes) validation error."
                self.update_page()
                return

            notebook_id = (notebook_id_field.value or "").strip()
            focus_prompt = (focus_prompt_field.value or "").strip()
            tone = str(tone_dropdown.value or "conversational")
            language = (language_field.value or "en").strip() or "en"

            def _run_generation() -> AudioDownloadArtifact:
                gateway = getattr(self.app, "_audio_gateway", None) or UnconfiguredAudioGateway()
                service = AudioStudioService(gateway=gateway)
                profile = PodcastHostProfile(
                    focus_prompt=focus_prompt,
                    tone=tone,
                    target_length_minutes=parsed_length,
                    language=language,
                )
                handle = service.generate_overview(notebook_id, profile)
                dl_gateway = (
                    getattr(self.app, "_audio_download_gateway", None)
                    or UnconfiguredAudioDownloadGateway()
                )
                dl_service = AudioDownloaderService(gateway=dl_gateway)
                return dl_service.download(handle, self.state.downloads_dir)

            def _on_complete(artifact: AudioDownloadArtifact) -> None:
                self.state.audio_artifacts.append(artifact)
                studio_status.value = (
                    f"Audio artifact ready: {artifact.audio_path} "
                    f"(transcript: {artifact.transcript_path})"
                )
                _render_artifacts()
                self.update_page()

            def _on_error(exc: BaseException) -> None:
                self.record_error(exc, studio_status)

            page = getattr(self.app, "_page", None)
            if self.coordinator.is_page_loop_running(page):
                studio_status.value = "Generating Audio Overview..."
                self.update_page()

            self.coordinator.run_background_task(
                _run_generation,
                page=page,
                on_complete=_on_complete,
                on_error=_on_error,
            )

        return ft.Column(
            controls=[
                notebook_id_field,
                focus_prompt_field,
                tone_dropdown,
                ft.Row(controls=[target_length_field, language_field], spacing=10),
                ft.FilledButton(
                    "Generate Audio Overview",
                    icon=ft.Icons.GRAPHIC_EQ,
                    on_click=_on_generate,
                ),
                studio_status,
                ft.Divider(),
                ft.Text("Generated Audio Artifacts", weight=ft.FontWeight.BOLD),
                artifact_list_col,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _build_citation_lineage_tab(self) -> ft.Control:
        min_confidence_field = ft.TextField(label="Minimum Confidence", value="0.2")
        lineage_status = ft.Text(
            f"Extracted Documents Tracked: {len(self.state.extracted_documents)}",
            italic=True,
        )
        lineage_edges_col = ft.Column(spacing=4)

        def _on_verify_lineage(_e: Any) -> None:  # noqa: ANN401
            raw_conf = (min_confidence_field.value or "0.2").strip()
            try:
                min_conf = float(raw_conf)
            except ValueError:
                min_confidence_field.error = "Enter a number between 0.0 and 1.0."
                self.update_page()
                return
            if not 0.0 <= min_conf <= 1.0:
                min_confidence_field.error = "Enter a number between 0.0 and 1.0."
                self.update_page()
                return
            min_confidence_field.error = None

            if not self.state.audio_artifacts:
                lineage_status.value = (
                    "No audio artifacts available. Generate an Audio Overview first."
                )
                self.update_page()
                return

            latest_artifact = self.state.audio_artifacts[-1]
            sources = list(self.state.extracted_documents)

            def _compute_graph() -> SourceLineageGraph:
                return CitationVerificationService().build_lineage_graph(
                    transcript_segments=latest_artifact.transcript_segments,
                    sources=sources,
                    min_confidence=min_conf,
                )

            def _on_complete(graph: SourceLineageGraph) -> None:
                unanchored = graph.get_unanchored_nodes()
                lineage_edges_col.controls = [
                    ft.Text(
                        f"{edge.transcript_node_id} -> {edge.source_node_id} "
                        f"[{edge.link_type.value}] (confidence={edge.confidence_score:.2f})"
                    )
                    for edge in graph.edges
                ]
                if not lineage_edges_col.controls:
                    lineage_edges_col.controls = [
                        ft.Text("No citation edges met the confidence threshold.", italic=True)
                    ]
                lineage_status.value = (
                    f"Verified {len(graph.edges)} citation edge(s) across "
                    f"{len(sources)} source(s); unanchored segments={len(unanchored)}."
                )
                self.update_page()

            def _on_error(exc: BaseException) -> None:
                self.record_error(exc, lineage_status)

            self.coordinator.run_background_task(
                _compute_graph,
                page=getattr(self.app, "_page", None),
                on_complete=_on_complete,
                on_error=_on_error,
            )

        return ft.Column(
            controls=[
                ft.Text("Source-to-Transcript Citation Lineage", weight=ft.FontWeight.BOLD),
                min_confidence_field,
                ft.FilledButton(
                    "Verify Citation Lineage",
                    icon=ft.Icons.ACCOUNT_TREE,
                    on_click=_on_verify_lineage,
                ),
                lineage_status,
                ft.Divider(),
                lineage_edges_col,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )
