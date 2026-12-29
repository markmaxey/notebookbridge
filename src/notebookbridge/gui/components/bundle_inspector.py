"""Shared two-column master-detail Bundle Inspector component (Feature 46.3).

Reused identically in both:
- Screen 3 (Preview & Sync) of Add New Sources
- Browse Local Library re-sync mode (Feature 46.2)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import flet as ft

from notebookbridge.gui.theme import (
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    SemanticPalette,
    get_semantic_palette,
    with_semantics,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

__all__ = [
    "BundleFileEntry",
    "BundleInspector",
    "BundleInspectorState",
    "BundleSummary",
    "format_reading_time",
    "sanitize_plain_english",
    "strip_bundle_framing",
]

_NB_SOURCE_COMMENT_RE = re.compile(
    r"<!--\s*nb-source:(?:start|end)\b[^>]*-->\s*",
    re.IGNORECASE,
)
_YAML_FRONTMATTER_RE = re.compile(
    r"\A---[ \t]*\r?\n.*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n)?",
    re.DOTALL,
)
_BUNDLE_HEADER_RE = re.compile(
    r"\A###\s+Bundle\s+\d+:[^\n]*\r?\n(?:Members:[^\n]*\r?\n)?\s*",
    re.IGNORECASE,
)

_WORDS_PER_MINUTE = 200
_CLI_HINT_RE = re.compile(
    r"(?:run\s+['\"]?notebookbridge\s+[^'\"]+['\"]?|"
    r"notebookbridge\s+auth|"
    r"uv\s+run\s+\S+)",
    re.IGNORECASE,
)
_TRACEBACK_RE = re.compile(
    r"Traceback \(most recent call last\):.*",
    re.IGNORECASE | re.DOTALL,
)

_ORIGIN_ICON_MAP: dict[str, ft.IconData] = {
    "folder": ft.Icons.FOLDER_OUTLINED,
    "local": ft.Icons.FOLDER_OUTLINED,
    "local_folder": ft.Icons.FOLDER_OUTLINED,
    "pdf": ft.Icons.PICTURE_AS_PDF_OUTLINED,
    "web": ft.Icons.PUBLIC,
    "email": ft.Icons.EMAIL_OUTLINED,
    "cloud": ft.Icons.CLOUD_OUTLINED,
    "cloud_drive": ft.Icons.CLOUD_OUTLINED,
    "media": ft.Icons.GRAPHIC_EQ,
}

_FILE_ICON_MAP: dict[str, ft.IconData] = {
    "md": ft.Icons.DESCRIPTION_OUTLINED,
    "markdown": ft.Icons.DESCRIPTION_OUTLINED,
    "pdf": ft.Icons.PICTURE_AS_PDF_OUTLINED,
    "txt": ft.Icons.ARTICLE_OUTLINED,
    "office": ft.Icons.TABLE_CHART_OUTLINED,
    "docx": ft.Icons.ARTICLE_OUTLINED,
    "web": ft.Icons.PUBLIC,
    "web_html": ft.Icons.PUBLIC,
    "html": ft.Icons.PUBLIC,
    "audio": ft.Icons.GRAPHIC_EQ,
    "audio_transcript": ft.Icons.GRAPHIC_EQ,
}


def format_reading_time(word_count: int) -> str:
    """Return human-friendly estimated reading time (~200 words/minute)."""
    safe_words = max(0, word_count)
    if safe_words < _WORDS_PER_MINUTE:
        return f"< 1 min read ({safe_words:,} words)"
    minutes = max(1, round(safe_words / _WORDS_PER_MINUTE))
    return f"~{minutes} min read ({safe_words:,} words)"


def sanitize_plain_english(text: str) -> str:
    """Remove raw tracebacks and CLI command hints from user-facing GUI text."""
    cleaned = _TRACEBACK_RE.sub(
        "This item could not be displayed right now. You can skip it or try again.",
        text,
    )
    cleaned = _CLI_HINT_RE.sub("", cleaned)
    return " ".join(cleaned.split()).strip()


def strip_bundle_framing(text: str) -> str:
    """Strip YAML frontmatter, nb-source framing comments, and synthetic bundle headers."""
    if not text:
        return ""
    cleaned = _BUNDLE_HEADER_RE.sub("", text)
    cleaned = _YAML_FRONTMATTER_RE.sub("", cleaned)
    cleaned = _NB_SOURCE_COMMENT_RE.sub("", cleaned)
    cleaned = _YAML_FRONTMATTER_RE.sub("", cleaned)
    return cleaned.strip()


_BYTES_PER_KB = 1024
_BYTES_PER_MB = _BYTES_PER_KB * _BYTES_PER_KB


def _format_file_size(num_bytes: int | None) -> str:
    if num_bytes is None or num_bytes < 0:
        return ""
    if num_bytes < _BYTES_PER_KB:
        return f"{num_bytes} B"
    if num_bytes < _BYTES_PER_MB:
        return f"{num_bytes / _BYTES_PER_KB:.1f} KB"
    return f"{num_bytes / _BYTES_PER_MB:.1f} MB"


def _origin_icon(icon_key: str) -> ft.IconData:
    return _ORIGIN_ICON_MAP.get(icon_key.lower().strip(), ft.Icons.FOLDER_OUTLINED)


def _file_icon(content_type: str) -> ft.IconData:
    return _FILE_ICON_MAP.get(content_type.lower().strip(), ft.Icons.INSERT_DRIVE_FILE_OUTLINED)


@dataclass(frozen=True)
class BundleFileEntry:
    """Immutable view model for a single itemized file inside a bundle."""

    file_id: str
    filename: str
    content_type: str
    word_count: int
    markdown_content: str
    plain_text: str
    warning_message: str | None = None
    is_low_yield: bool = False
    is_unreadable: bool = False
    sha256: str = ""
    mime_type: str = ""
    internal_path: str = ""
    source_path: str = ""
    file_size_bytes: int | None = None
    page_count: int | None = None
    transcription_tier: str = ""
    modified_date: str = ""


@dataclass(frozen=True)
class BundleSummary:
    """Immutable view model shared by newly built previews and local library re-sync."""

    bundle_id: str
    title: str
    created_date: str
    added_date: str
    word_count: int
    tags: tuple[str, ...] = ()
    source_origin_label: str = "Local Folder"
    source_origin_icon: str = "folder"
    synced_targets: tuple[str, ...] = ()
    slug: str = ""
    files: tuple[BundleFileEntry, ...] = ()


@dataclass
class BundleInspectorState:
    """Decoupled selection vs. inspection state preserved across expand/collapse."""

    selected_bundle_ids: set[str] = field(default_factory=set)
    active_bundle_id: str | None = None
    active_file_id: str | None = None
    active_tab: Literal["details", "content"] = "details"
    show_plain_text: bool = False
    is_expanded: bool = False
    master_scroll_offset: float = 0.0
    detail_scroll_offset: float = 0.0


class BundleInspector:
    """Self-contained Flet 1.1.4 two-column master-detail Bundle Inspector."""

    def __init__(  # noqa: PLR0913
        self,
        bundles: Sequence[BundleSummary] = (),
        *,
        page: ft.Page | None = None,
        palette: SemanticPalette | None = None,
        on_selection_change: Callable[[set[str]], None] | None = None,
        mode_label: str = "preview",
        embedded_in_scroll: bool = False,
    ) -> None:
        self._page = page
        self._palette = palette if palette is not None else get_semantic_palette(is_dark=False)
        self._on_selection_change = on_selection_change
        self.mode_label = mode_label
        self._embedded_in_scroll = embedded_in_scroll
        self._bundles: list[BundleSummary] = list(bundles)
        self.state = BundleInspectorState()
        self._ensure_valid_active_selection()

        pane_expand = not embedded_in_scroll
        pane_scroll = None if embedded_in_scroll else ft.ScrollMode.AUTO
        self._root: ft.Container = ft.Container(expand=pane_expand)
        self._master_column: ft.Column = ft.Column(
            spacing=SPACING_S,
            scroll=pane_scroll,
            expand=pane_expand,
        )
        self._detail_column: ft.Column = ft.Column(
            spacing=SPACING_S,
            scroll=pane_scroll,
            expand=pane_expand,
        )
        self._selected_badge_text = ft.Text(
            self._selected_badge_label(),
            size=12,
            color=self._palette.on_surface_variant,
        )
        self._expand_btn = ft.OutlinedButton(
            content="Expand",
            icon=ft.Icons.OPEN_IN_FULL,
            tooltip="Expand Bundle Inspector to full screen",
            on_click=lambda _e: self.expand(),
        )
        self._collapse_btn = ft.OutlinedButton(
            content="Collapse",
            icon=ft.Icons.CLOSE_FULLSCREEN,
            tooltip="Collapse Bundle Inspector",
            on_click=lambda _e: self.collapse(),
        )
        self._details_tab_btn = ft.FilledButton(
            content="Details",
            icon=ft.Icons.INFO_OUTLINE,
            tooltip="Show plain-English bundle details",
            on_click=lambda _e: self.set_tab("details"),
        )
        self._content_tab_btn = ft.OutlinedButton(
            content="File Content",
            icon=ft.Icons.ARTICLE_OUTLINED,
            tooltip="Show formatted file content",
            on_click=lambda _e: self.set_tab("content"),
        )
        self._plain_text_switch = ft.Switch(
            label="Show plain text",
            value=self.state.show_plain_text,
            tooltip="Toggle raw plain text inspection",
            on_change=self._on_plain_text_toggled,
        )
        self._technical_tile = ft.ExpansionTile(
            title=ft.Text("Technical details", size=13, weight=ft.FontWeight.W_600),
            subtitle=ft.Text(
                "Hashes, identifiers, file types, and storage paths",
                size=11,
                color=self._palette.on_surface_variant,
            ),
            expanded=False,
            controls=[],
        )
        self._expand_dialog: ft.AlertDialog | None = None
        self._body_container: ft.Container = ft.Container(expand=pane_expand)
        self._refresh_all_controls()

    # --- Public State & Data API ---

    @property
    def bundles(self) -> tuple[BundleSummary, ...]:
        """Current immutable bundle list displayed by the inspector."""
        return tuple(self._bundles)

    @property
    def active_bundle(self) -> BundleSummary | None:
        """Currently inspected bundle (independent of checkbox state)."""
        if self.state.active_bundle_id is None:
            return None
        for bundle in self._bundles:
            if bundle.bundle_id == self.state.active_bundle_id:
                return bundle
        return None

    @property
    def active_file(self) -> BundleFileEntry | None:
        """Currently inspected file within the active bundle."""
        bundle = self.active_bundle
        if bundle is None or not bundle.files:
            return None
        if self.state.active_file_id is not None:
            for entry in bundle.files:
                if entry.file_id == self.state.active_file_id:
                    return entry
        return bundle.files[0]

    def set_palette(self, palette: SemanticPalette) -> None:
        """Update active semantic palette (light/dark) and refresh rendered controls."""
        self._palette = palette
        self._refresh_all_controls()
        self._apply_mounted_update(self._root)

    def update_bundles(self, bundles: Sequence[BundleSummary]) -> None:
        """Replace displayed bundles while preserving valid selections and active item."""
        self._bundles = list(bundles)
        valid_ids = {b.bundle_id for b in self._bundles}
        self.state.selected_bundle_ids &= valid_ids
        self._ensure_valid_active_selection()
        self._refresh_all_controls()
        self._apply_mounted_update(self._root)

    def toggle_bundle_checked(self, bundle_id: str, *, checked: bool | None = None) -> None:
        """Toggle or set selection checkbox for *bundle_id* without changing active inspection."""
        if not any(b.bundle_id == bundle_id for b in self._bundles):
            return
        should_check = (
            checked if checked is not None else bundle_id not in self.state.selected_bundle_ids
        )
        if should_check:
            self.state.selected_bundle_ids.add(bundle_id)
        else:
            self.state.selected_bundle_ids.discard(bundle_id)
        self._selected_badge_text.value = self._selected_badge_label()
        self._render_master_pane()
        self._apply_mounted_update(self._selected_badge_text)
        self._apply_mounted_update(self._master_column)
        if self._on_selection_change is not None:
            self._on_selection_change(set(self.state.selected_bundle_ids))

    def select_bundle(self, bundle_id: str) -> None:
        """Inspect *bundle_id* in the right-hand pane without toggling any checkbox."""
        target = next((b for b in self._bundles if b.bundle_id == bundle_id), None)
        if target is None:
            return
        self.state.active_bundle_id = target.bundle_id
        self.state.active_file_id = target.files[0].file_id if target.files else None
        self._render_master_pane()
        self._render_detail_pane()
        self._apply_mounted_update(self._master_column)
        self._apply_mounted_update(self._detail_column)

    def select_file(self, file_id: str) -> None:
        """Inspect *file_id* inside the active bundle without toggling any checkbox."""
        bundle = self.active_bundle
        if bundle is None:
            return
        if any(f.file_id == file_id for f in bundle.files):
            self.state.active_file_id = file_id
            self._render_master_pane()
            self._render_detail_pane()
            self._apply_mounted_update(self._master_column)
            self._apply_mounted_update(self._detail_column)

    def set_tab(self, tab: Literal["details", "content"]) -> None:
        """Switch the right-hand detail pane between Details and File Content."""
        self.state.active_tab = tab
        self._sync_tab_button_styles()
        self._render_detail_pane()
        self._apply_mounted_update(self._detail_column)
        self._apply_mounted_update(self._root)

    def set_show_plain_text(self, enabled: bool) -> None:  # noqa: FBT001
        """Toggle raw plain text vs formatted ft.Markdown on the File Content tab."""
        self.state.show_plain_text = bool(enabled)
        self._plain_text_switch.value = self.state.show_plain_text
        self._render_detail_pane()
        self._apply_mounted_update(self._detail_column)

    def expand(self) -> None:
        """Open full-screen overlay while keeping exact BundleInspectorState intact."""
        self.state.is_expanded = True
        self._refresh_all_controls()
        if self._page is not None:
            self._expand_dialog = ft.AlertDialog(
                modal=False,
                title=ft.Row(
                    controls=[
                        ft.Text(
                            "Bundle Inspector",
                            size=16,
                            weight=ft.FontWeight.BOLD,
                            expand=True,
                        ),
                        with_semantics("Collapse Bundle Inspector", self._collapse_btn),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                content=ft.Container(
                    content=self._build_split_pane(),
                    width=1120,
                    height=560,
                    expand=True,
                ),
                on_dismiss=lambda _e: self.collapse(),
            )
            open_fn = getattr(self._page, "open", None)
            if callable(open_fn):
                open_fn(self._expand_dialog)
            else:
                show_fn = getattr(self._page, "show_dialog", None)
                if callable(show_fn):
                    show_fn(self._expand_dialog)

    def collapse(self) -> None:
        """Close full-screen overlay and return to the embedded split pane."""
        if not self.state.is_expanded:
            return
        self.state.is_expanded = False
        if self._expand_dialog is not None:
            self._expand_dialog.open = False
            close_fn = getattr(self._page, "close", None)
            if callable(close_fn):
                close_fn(self._expand_dialog)
            self._expand_dialog = None
        self._refresh_all_controls()
        self._apply_mounted_update(self._root)

    def handle_key_event(self, key: str) -> bool:
        """Handle Escape key to collapse the full-screen overlay."""
        if self.state.is_expanded and key.lower() == "escape":
            self.collapse()
            return True
        return False

    def collect_visible_text(self) -> str:
        """Return plain-English summary text rendered in active tabs for audit checks."""
        parts: list[str] = []
        bundle = self.active_bundle
        if bundle is not None:
            parts.extend([bundle.title, bundle.source_origin_label, *bundle.tags])
            parts.extend(bundle.synced_targets)
            active_file = self.active_file
            if active_file is not None:
                parts.append(active_file.filename)
                if active_file.warning_message:
                    parts.append(sanitize_plain_english(active_file.warning_message))
                elif active_file.is_unreadable:
                    parts.append(
                        "This file could not be read or appears empty. "
                        "You can skip it or add a clearer copy."
                    )
                elif active_file.is_low_yield:
                    parts.append(
                        "This scanned PDF contains very little readable text. "
                        "You can still sync it or replace it with a clearer copy."
                    )
                parts.append(
                    active_file.plain_text
                    if self.state.show_plain_text
                    else active_file.markdown_content
                )
        return "\n".join(parts)

    def build(self) -> ft.Control:
        """Build and return the embedded two-column Bundle Inspector control."""
        self._refresh_all_controls()
        return with_semantics("Bundle Inspector", self._root)

    # --- Internal Helpers ---

    def _ensure_valid_active_selection(self) -> None:
        if not self._bundles:
            self.state.active_bundle_id = None
            self.state.active_file_id = None
            return
        bundle_ids = {b.bundle_id for b in self._bundles}
        if self.state.active_bundle_id not in bundle_ids:
            first = self._bundles[0]
            self.state.active_bundle_id = first.bundle_id
            self.state.active_file_id = first.files[0].file_id if first.files else None
            return
        active = self.active_bundle
        if active is not None:
            file_ids = {f.file_id for f in active.files}
            if self.state.active_file_id not in file_ids:
                self.state.active_file_id = active.files[0].file_id if active.files else None

    def _selected_badge_label(self) -> str:
        count = len(self.state.selected_bundle_ids)
        return f"{count} selected"

    def _on_plain_text_toggled(self, e: Any) -> None:  # noqa: ANN401
        val = bool(getattr(getattr(e, "control", None), "value", not self.state.show_plain_text))
        self.set_show_plain_text(val)

    def _sync_tab_button_styles(self) -> None:
        if self.state.active_tab == "details":
            self._details_tab_btn.icon = ft.Icons.INFO
            self._content_tab_btn.icon = ft.Icons.ARTICLE_OUTLINED
        else:
            self._details_tab_btn.icon = ft.Icons.INFO_OUTLINE
            self._content_tab_btn.icon = ft.Icons.ARTICLE

    def _refresh_all_controls(self) -> None:
        self._selected_badge_text.value = self._selected_badge_label()
        self._sync_tab_button_styles()
        self._render_master_pane()
        self._render_detail_pane()

        header_row = ft.Row(
            controls=[
                ft.Text(
                    "Bundle Inspector",
                    size=15,
                    weight=ft.FontWeight.BOLD,
                ),
                self._selected_badge_text,
                with_semantics("Expand Bundle Inspector", self._expand_btn),
            ],
            spacing=SPACING_S,
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self._body_container.content = self._build_split_pane()
        pane_expand = not self._embedded_in_scroll
        self._root.content = ft.Column(
            controls=[header_row, self._body_container],
            spacing=SPACING_S,
            expand=pane_expand,
        )
        self._root.padding = SPACING_S
        self._root.border = ft.Border.all(1, ft.Colors.OUTLINE_VARIANT)
        self._root.border_radius = 8

    def _build_split_pane(self) -> ft.Control:
        pane_expand = not self._embedded_in_scroll
        master_pane = ft.Container(
            content=self._master_column,
            width=340,
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=8,
        )
        detail_tabs = ft.Row(
            controls=[
                with_semantics("Bundle Inspector Details tab", self._details_tab_btn),
                with_semantics("Bundle Inspector File Content tab", self._content_tab_btn),
            ],
            spacing=SPACING_S,
            wrap=True,
        )
        detail_pane = ft.Container(
            content=ft.Column(
                controls=[detail_tabs, ft.Divider(height=1), self._detail_column],
                spacing=SPACING_S,
                expand=pane_expand,
            ),
            expand=True,
            padding=SPACING_S,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=8,
        )
        return ft.Row(
            controls=[master_pane, detail_pane],
            spacing=SPACING_S,
            expand=pane_expand,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def _build_pill(
        self,
        text: str,
        *,
        bgcolor: str | None = None,
        color: str | None = None,
    ) -> ft.Container:
        return ft.Container(
            content=ft.Text(
                text,
                size=11,
                color=color or self._palette.on_surface_variant,
                weight=ft.FontWeight.W_500,
            ),
            padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=2),
            bgcolor=bgcolor or self._palette.surface_container,
            border_radius=12,
        )

    def _render_master_pane(self) -> None:
        controls: list[ft.Control] = [
            ft.Text(
                "BUNDLES (click to inspect)",
                size=11,
                weight=ft.FontWeight.BOLD,
                color=self._palette.on_surface_variant,
            )
        ]
        if not self._bundles:
            controls.append(
                ft.Text(
                    "No bundles available to inspect yet.",
                    size=12,
                    color=self._palette.on_surface_variant,
                )
            )
            self._master_column.controls = controls
            return

        for bundle in self._bundles:
            is_checked = bundle.bundle_id in self.state.selected_bundle_ids
            is_active = bundle.bundle_id == self.state.active_bundle_id
            has_warning = any(f.is_low_yield or f.is_unreadable for f in bundle.files)
            checkbox = with_semantics(
                f"Select bundle {bundle.title}",
                ft.Checkbox(
                    value=is_checked,
                    on_change=lambda e, bid=bundle.bundle_id: self.toggle_bundle_checked(
                        bid,
                        checked=bool(getattr(getattr(e, "control", None), "value", False)),
                    ),
                ),
            )
            pill_row = ft.Row(
                controls=[
                    self._build_pill(target)
                    for target in (bundle.synced_targets or ("Local Library",))
                ],
                spacing=SPACING_XS,
                run_spacing=SPACING_XS,
                wrap=True,
            )
            card_body_items: list[ft.Control] = [
                ft.Row(
                    controls=[
                        ft.Text(
                            bundle.title,
                            size=13,
                            weight=ft.FontWeight.W_600,
                            expand=True,
                        ),
                        *(
                            [ft.Icon(ft.Icons.WARNING_AMBER, size=16, color=self._palette.warning)]
                            if has_warning
                            else []
                        ),
                    ],
                    spacing=SPACING_XS,
                ),
                ft.Text(
                    f"{len(bundle.files)} files | {bundle.word_count:,} words",
                    size=11,
                    color=self._palette.on_surface_variant,
                ),
                pill_row,
            ]
            inspect_target = with_semantics(
                f"Inspect bundle {bundle.title}",
                ft.Container(
                    content=ft.Column(controls=card_body_items, spacing=SPACING_XS),
                    expand=True,
                    ink=True,
                    tooltip=f"Inspect {bundle.title}",
                    on_click=lambda _e, bid=bundle.bundle_id: self.select_bundle(bid),
                ),
            )
            controls.append(
                ft.Container(
                    content=ft.Row(
                        controls=[checkbox, inspect_target],
                        spacing=SPACING_XS,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                    padding=SPACING_S,
                    border=ft.Border.all(
                        2 if is_active else 1,
                        self._palette.info if is_active else ft.Colors.OUTLINE_VARIANT,
                    ),
                    border_radius=8,
                    bgcolor=self._palette.surface_container if is_active else None,
                )
            )

        active = self.active_bundle
        if active is not None:
            controls.append(ft.Divider(height=1))
            controls.append(
                ft.Text(
                    f'FILES IN "{active.title}"',
                    size=11,
                    weight=ft.FontWeight.BOLD,
                    color=self._palette.on_surface_variant,
                )
            )
            for entry in active.files:
                is_selected_file = self.active_file is not None and (
                    self.active_file.file_id == entry.file_id
                )
                row_items: list[ft.Control] = [
                    ft.Icon(_file_icon(entry.content_type), size=16),
                    ft.Text(
                        entry.filename,
                        size=12,
                        weight=ft.FontWeight.W_600 if is_selected_file else ft.FontWeight.NORMAL,
                        expand=True,
                    ),
                ]
                if entry.is_low_yield or entry.is_unreadable:
                    row_items.append(
                        with_semantics(
                            f"Warning for file {entry.filename}",
                            ft.Icon(
                                ft.Icons.WARNING_AMBER,
                                size=16,
                                color=self._palette.warning,
                                tooltip="This file has limited or missing readable text",
                            ),
                        )
                    )
                controls.append(
                    with_semantics(
                        f"Inspect file {entry.filename}",
                        ft.Container(
                            content=ft.Row(controls=row_items, spacing=SPACING_S),
                            padding=ft.Padding.symmetric(horizontal=SPACING_S, vertical=6),
                            border_radius=6,
                            bgcolor=self._palette.surface_container if is_selected_file else None,
                            ink=True,
                            tooltip=f"Inspect {entry.filename}",
                            on_click=lambda _e, fid=entry.file_id: self.select_file(fid),
                        ),
                    )
                )

        self._master_column.controls = controls

    def _render_detail_pane(self) -> None:
        bundle = self.active_bundle
        if bundle is None:
            self._detail_column.controls = [
                ft.Text(
                    "Select a bundle on the left to inspect its details and content.",
                    size=13,
                    color=self._palette.on_surface_variant,
                )
            ]
            return

        if self.state.active_tab == "details":
            self._detail_column.controls = self._build_details_tab_controls(bundle)
        else:
            self._detail_column.controls = self._build_content_tab_controls(bundle)

    def _build_details_tab_controls(self, bundle: BundleSummary) -> list[ft.Control]:
        active_file = self.active_file
        summary_card = ft.Card(
            content=ft.Container(
                content=ft.Column(
                    controls=[
                        ft.Text(bundle.title, size=16, weight=ft.FontWeight.BOLD),
                        ft.Text(
                            f"Created: {bundle.created_date} | Added: {bundle.added_date}",
                            size=12,
                            color=self._palette.on_surface_variant,
                        ),
                        ft.Text(
                            format_reading_time(bundle.word_count),
                            size=12,
                            weight=ft.FontWeight.W_500,
                        ),
                    ],
                    spacing=SPACING_XS,
                ),
                padding=SPACING_M,
            )
        )
        origin_row = ft.Row(
            controls=[
                ft.Text("Source Origin:", size=12, weight=ft.FontWeight.W_600),
                ft.Icon(_origin_icon(bundle.source_origin_icon), size=16),
                ft.Text(bundle.source_origin_label, size=12),
            ],
            spacing=SPACING_S,
            wrap=True,
        )
        tags_row = ft.Row(
            controls=[
                ft.Text("Topics / Tags:", size=12, weight=ft.FontWeight.W_600),
                *(
                    [self._build_pill(tag) for tag in bundle.tags]
                    if bundle.tags
                    else [ft.Text("None", size=12, color=self._palette.on_surface_variant)]
                ),
            ],
            spacing=SPACING_XS,
            run_spacing=SPACING_XS,
            wrap=True,
        )
        synced_row = ft.Row(
            controls=[
                ft.Text("Synced To:", size=12, weight=ft.FontWeight.W_600),
                *(
                    [self._build_pill(t) for t in bundle.synced_targets]
                    if bundle.synced_targets
                    else [self._build_pill("Local Library")]
                ),
            ],
            spacing=SPACING_XS,
            run_spacing=SPACING_XS,
            wrap=True,
        )
        file_meta_controls: list[ft.Control] = []
        if active_file is not None:
            orig_path = active_file.source_path or active_file.internal_path
            meta_items: list[str] = []
            if active_file.content_type:
                meta_items.append(f"Type: {active_file.content_type}")
            size_label = _format_file_size(active_file.file_size_bytes)
            if size_label:
                meta_items.append(f"Size: {size_label}")
            meta_items.append(f"Words: {active_file.word_count:,}")
            if active_file.page_count is not None and active_file.page_count > 0:
                meta_items.append(f"Pages: {active_file.page_count}")
            if active_file.transcription_tier:
                meta_items.append(f"Tier: {active_file.transcription_tier}")
            if active_file.modified_date:
                meta_items.append(f"Modified: {active_file.modified_date}")
            if orig_path:
                file_meta_controls.append(
                    ft.Text(
                        f"Original path: {orig_path}",
                        size=12,
                        selectable=True,
                        color=self._palette.on_surface_variant,
                    )
                )
            if meta_items:
                file_meta_controls.append(
                    ft.Text(
                        " | ".join(meta_items),
                        size=12,
                        color=self._palette.on_surface_variant,
                    )
                )

        tech_lines: list[ft.Control] = [
            ft.Text(f"Bundle slug: {bundle.slug or 'n/a'}", size=11, selectable=True),
        ]
        if active_file is not None:
            tech_lines.extend(
                [
                    ft.Text(f"SHA-256: {active_file.sha256 or 'n/a'}", size=11, selectable=True),
                    ft.Text(
                        f"MIME type: {active_file.mime_type or 'n/a'}", size=11, selectable=True
                    ),
                    ft.Text(
                        f"Internal path: {active_file.internal_path or 'n/a'}",
                        size=11,
                        selectable=True,
                    ),
                ]
            )
        self._technical_tile.controls = tech_lines
        self._technical_tile.expanded = False

        return [
            summary_card,
            *file_meta_controls,
            origin_row,
            tags_row,
            synced_row,
            with_semantics("Technical details", self._technical_tile),
        ]

    def _build_content_tab_controls(self, bundle: BundleSummary) -> list[ft.Control]:
        active_file = self.active_file
        if active_file is None:
            return [
                ft.Text(
                    f'No files found in "{bundle.title}".',
                    size=13,
                    color=self._palette.on_surface_variant,
                )
            ]

        controls: list[ft.Control] = [
            ft.Text(active_file.filename, size=14, weight=ft.FontWeight.W_600),
        ]
        if active_file.is_low_yield or active_file.is_unreadable:
            raw_msg = active_file.warning_message or (
                "This file could not be read or appears empty. "
                "You can skip it or add a clearer copy."
                if active_file.is_unreadable
                else "This scanned PDF contains very little readable text. "
                "You can still sync it or replace it with a clearer copy."
            )
            banner = ft.Container(
                content=ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.WARNING_AMBER, size=18, color=self._palette.warning),
                        ft.Text(
                            sanitize_plain_english(raw_msg),
                            size=12,
                            color=self._palette.warning,
                            expand=True,
                        ),
                    ],
                    spacing=SPACING_S,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                ),
                bgcolor=self._palette.warning_bg,
                border=ft.Border.all(1, self._palette.warning),
                border_radius=6,
                padding=SPACING_S,
            )
            controls.append(banner)

        display_plain = strip_bundle_framing(active_file.plain_text)
        display_md = strip_bundle_framing(active_file.markdown_content)
        compact_md_style = ft.MarkdownStyleSheet(
            p_text_style=ft.TextStyle(size=13),
            h1_text_style=ft.TextStyle(size=15, weight=ft.FontWeight.BOLD),
            h2_text_style=ft.TextStyle(size=14, weight=ft.FontWeight.W_600),
            h3_text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600),
            code_text_style=ft.TextStyle(size=12),
            block_spacing=6,
        )
        if self.state.show_plain_text:
            controls.append(
                ft.Container(
                    content=ft.Text(
                        display_plain,
                        size=12,
                        selectable=True,
                    ),
                    padding=SPACING_S,
                    bgcolor=self._palette.surface_container,
                    border_radius=6,
                )
            )
        else:
            controls.append(
                ft.Markdown(
                    value=display_md,
                    selectable=True,
                    extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                    md_style_sheet=compact_md_style,
                )
            )

        footer_bar = ft.Row(
            controls=[
                ft.Text(
                    format_reading_time(active_file.word_count),
                    size=11,
                    color=self._palette.on_surface_variant,
                ),
                with_semantics("Show plain text", self._plain_text_switch),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
        )
        controls.append(ft.Divider(height=1))
        controls.append(footer_bar)
        return controls

    @staticmethod
    def _apply_mounted_update(control: Any) -> None:  # noqa: ANN401
        if control is None:
            return
        try:
            page = control.page
        except RuntimeError:
            return
        if page is not None:
            control.update()
