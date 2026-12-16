"""Passive Source Library view placeholder for NotebookBridge GUI.

Provides shell-mountable controls for Task 3.1; full filtering, sorting,
and batch actions are completed in Task 3.2.
"""

from __future__ import annotations

from typing import Any

import flet as ft


class SourceLibraryView:
    """Presentation view for local Markdown Source Library."""

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        self.app = app
        self._built_control: ft.Control | None = None

    def build(self) -> ft.Control:
        """Construct Flet control tree for Source Library."""
        self._built_control = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.LIBRARY_BOOKS, size=24, color=ft.Colors.PRIMARY),
                            ft.Text("Source Library", size=22, weight=ft.FontWeight.BOLD),
                        ],
                        spacing=8,
                    ),
                    ft.Text(
                        "Search, filter, and organize local Markdown sources across notebooks.",
                        size=13,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    ft.Divider(height=10),
                    ft.Container(
                        content=ft.Text("No local sources loaded yet. Indexing workspace..."),
                        padding=16,
                    ),
                ],
                spacing=12,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            ),
            padding=16,
            expand=True,
        )
        return self._built_control


def build_source_library_view(app: Any) -> ft.Control:  # noqa: ANN401
    """Factory creating and building a SourceLibraryView control container."""
    return SourceLibraryView(app).build()
