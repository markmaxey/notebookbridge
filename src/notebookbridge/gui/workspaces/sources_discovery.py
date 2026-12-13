"""Sources & Discovery workspace builder."""

from __future__ import annotations

from typing import Any

import flet as ft

from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace


class SourcesDiscoveryWorkspace(BaseWorkspace):
    """Workspace 2: Source Checklist, Local & Cloud, Web Crawl & IMAP, Media & Recommender."""

    workspace_name = WorkspaceName.SOURCES_DISCOVERY

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Sources & Discovery."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Source Checklist", self._build_checklist_tab()),
                        ("Local & Cloud", self._build_local_cloud_tab()),
                        ("Web Crawl & IMAP", self._build_crawl_imap_tab()),
                        ("Media & Recommender", self._build_media_recommender_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    def _build_checklist_tab(self) -> ft.Control:
        legacy_builder = getattr(self.app, "_build_source_checklist_view", None)
        if callable(legacy_builder):
            ctrl = legacy_builder()
            if isinstance(ctrl, ft.Control):
                return ctrl

        total = len(self.state.candidate_sources)
        selected = sum(1 for item in self.state.candidate_sources if item.get("selected"))
        return ft.Column(
            controls=[
                ft.Text(f"Candidate Sources ({selected} / {total} selected)"),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Select All",
                            icon=ft.Icons.CHECK_BOX,
                            on_click=lambda _e: self._toggle_all(selected=True),
                        ),
                        ft.OutlinedButton(
                            "Deselect All",
                            icon=ft.Icons.CHECK_BOX_OUTLINE_BLANK,
                            on_click=lambda _e: self._toggle_all(selected=False),
                        ),
                    ],
                    spacing=10,
                ),
            ],
            spacing=12,
            expand=True,
        )

    def _toggle_all(self, *, selected: bool) -> None:
        if selected and hasattr(self.app, "select_all_candidates"):
            self.app.select_all_candidates()
        elif not selected and hasattr(self.app, "deselect_all_candidates"):
            self.app.deselect_all_candidates()
        else:
            for item in self.state.candidate_sources:
                item["selected"] = selected
            self.update_page()

    def _build_local_cloud_tab(self) -> ft.Control:
        scan_status = ft.Text("Ready to scan local directory or queue cloud URL.", italic=True)
        dir_field = ft.TextField(
            label="Local Directory Path",
            value=str(self.state.downloads_dir),
        )
        cloud_url_field = ft.TextField(
            label="Cloud Storage / Web Clipper URL",
            value="",
        )

        def _on_scan(_e: Any) -> None:  # noqa: ANN401
            target = (dir_field.value or "").strip()
            if not target:
                dir_field.error = "Enter a directory path to scan."
                self.update_page()
                return
            dir_field.error = None
            try:
                loader = getattr(self.app, "load_candidate_sources_from_path", None)
                if callable(loader):
                    self.coordinator.run_background_task(
                        loader,
                        target,
                        page=getattr(self.app, "_page", None),
                        on_complete=lambda _res: self._set_status(
                            scan_status,
                            f"Scanned sources from {target}",
                        ),
                        on_error=lambda exc: self.record_error(exc, scan_status),
                    )
            except Exception as exc:  # noqa: BLE001
                self.record_error(exc, scan_status)

        def _on_queue_cloud(_e: Any) -> None:  # noqa: ANN401
            url = (cloud_url_field.value or "").strip()
            if not url:
                cloud_url_field.error = "Enter a cloud or web URL."
                self.update_page()
                return
            cloud_url_field.error = None
            added = self.state.merge_candidates(
                [
                    {
                        "id": f"cloud_{len(self.state.candidate_sources) + 1}",
                        "title": url,
                        "file_type": "web",
                        "word_count": 0,
                        "selected": True,
                        "path_or_url": url,
                    }
                ]
            )
            self._set_status(scan_status, f"Queued {added} cloud URL(s).")

        return ft.Column(
            controls=[
                dir_field,
                ft.FilledButton("Scan Local Path", icon=ft.Icons.FOLDER_OPEN, on_click=_on_scan),
                ft.Divider(),
                cloud_url_field,
                ft.OutlinedButton(
                    "Queue Cloud URL",
                    icon=ft.Icons.CLOUD_DOWNLOAD,
                    on_click=_on_queue_cloud,
                ),
                scan_status,
            ],
            spacing=12,
            expand=True,
        )

    def _build_crawl_imap_tab(self) -> ft.Control:
        crawl_status = ft.Text(
            "Configure web crawl depth or IMAP folder ingestion.",
            italic=True,
        )
        seed_url_field = ft.TextField(label="Seed Web URL", value="")
        max_depth_field = ft.TextField(label="Max Crawl Depth", value="2")
        imap_folder_field = ft.TextField(label="IMAP Folder", value="INBOX")

        def _on_queue_crawl(_e: Any) -> None:  # noqa: ANN401
            url = (seed_url_field.value or "").strip()
            if not url:
                seed_url_field.error = "Enter a valid HTTP/HTTPS URL."
                self.update_page()
                return
            seed_url_field.error = None
            added = self.state.merge_candidates(
                [
                    {
                        "id": f"crawl_{len(self.state.candidate_sources) + 1}",
                        "title": url,
                        "file_type": "web",
                        "word_count": 0,
                        "selected": True,
                        "path_or_url": url,
                    }
                ]
            )
            self._set_status(
                crawl_status,
                f"Queued {added} crawl seed(s) at depth {max_depth_field.value}.",
            )

        return ft.Column(
            controls=[
                seed_url_field,
                max_depth_field,
                ft.FilledButton(
                    "Queue Web Crawl",
                    icon=ft.Icons.LANGUAGE,
                    on_click=_on_queue_crawl,
                ),
                ft.Divider(),
                imap_folder_field,
                crawl_status,
            ],
            spacing=12,
            expand=True,
        )

    def _build_media_recommender_tab(self) -> ft.Control:
        media_status = ft.Text(
            "Queue media playlists or generate topic recommendations.",
            italic=True,
        )
        media_url_field = ft.TextField(label="Media / Playlist URL", value="")
        stt_checkbox = ft.Checkbox(label="Enable Local Audio STT Fallback", value=True)
        topic_field = ft.TextField(label="Recommender Topic Prompt", value="")

        def _on_queue_media(_e: Any) -> None:  # noqa: ANN401
            url = (media_url_field.value or "").strip()
            if not url:
                media_url_field.error = "Enter a media URL."
                self.update_page()
                return
            media_url_field.error = None
            added = self.state.merge_candidates(
                [
                    {
                        "id": f"media_{len(self.state.candidate_sources) + 1}",
                        "title": url,
                        "file_type": "media",
                        "word_count": 0,
                        "selected": True,
                        "path_or_url": url,
                    }
                ]
            )
            self._set_status(
                media_status,
                f"Queued {added} media source(s) (STT={stt_checkbox.value}).",
            )

        return ft.Column(
            controls=[
                media_url_field,
                stt_checkbox,
                ft.FilledButton(
                    "Queue Media Source",
                    icon=ft.Icons.AUDIO_FILE,
                    on_click=_on_queue_media,
                ),
                ft.Divider(),
                topic_field,
                media_status,
            ],
            spacing=12,
            expand=True,
        )

    def _set_status(self, control: ft.Text, message: str) -> None:
        control.value = message
        self.update_page()
