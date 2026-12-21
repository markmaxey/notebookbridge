"""BDD step definitions for TD-046 layout, contrast, and accessibility snapshot assertions."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.theme import (
    SPACING_M,
    SPACING_S,
    SPACING_XL,
    SPACING_XS,
    build_dark_theme,
    build_light_theme,
    get_semantic_palette,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import SourceLibraryEntry

FEATURE_FILE = "../../features/e2e/td046_layout_and_contrast_snapshots.feature"

_DARK_BG_SLATE_900 = "#0f172a"


class _InMemoryConnection(Connection):
    """Real in-memory Flet Connection for headless Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_headless_page(width: float = 1280, height: float = 800) -> tuple[Session, ft.Page]:
    conn = _InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    page.width = width
    page.height = height
    return sess, page


def _build_app(
    tmp_path: Path,
    *,
    width: float = 1280,
    height: float = 800,
    form_factor: str = "DESKTOP",
) -> tuple[Session, NotebookBridgeUniversalApp]:
    cfg_file = tmp_path / "config.json"
    store = AppConfigStore(cfg_file)
    cfg = store.load()
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)
    cfg.workspace_dir = str(ws_dir)
    cfg.state_dir = str(st_dir)
    cfg.downloads_dir = str(dl_dir)
    store.save(cfg)

    sess, page = _create_headless_page(width=width, height=height)
    app = NotebookBridgeUniversalApp(
        form_factor=form_factor,
        config_store=store,
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
    )
    app.main(page)
    return sess, app


def _relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance for an #RRGGBB hex string."""
    raw = hex_color.strip().lstrip("#")
    assert len(raw) == 6, f"Expected #RRGGBB hex color, got {hex_color!r}"

    def _channel(value: int) -> float:
        srgb = value / 255.0
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    r = _channel(int(raw[0:2], 16))
    g = _channel(int(raw[2:4], 16))
    b = _channel(int(raw[4:6], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two #RRGGBB hex colors."""
    lum1 = _relative_luminance(fg_hex)
    lum2 = _relative_luminance(bg_hex)
    lighter = max(lum1, lum2)
    darker = min(lum1, lum2)
    return (lighter + 0.05) / (darker + 0.05)


def _walk_controls(root: Any) -> list[Any]:
    """Depth-first traversal over a Flet control tree."""
    nodes: list[Any] = []
    stack: list[Any] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        nodes.append(node)
        for attr in ("controls", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title", "label", "leading", "trailing"):
            child = getattr(node, attr, None)
            if isinstance(child, ft.Control):
                stack.append(child)
    return nodes


def _find_scrollable_columns(root: Any) -> list[ft.Column]:
    return [
        node
        for node in _walk_controls(root)
        if isinstance(node, ft.Column) and node.scroll == ft.ScrollMode.ALWAYS
    ]


def _make_sample_entry(index: int) -> SourceLibraryEntry:
    ts = datetime(2026, 6, 1, 12, 0, tzinfo=UTC).isoformat()
    digest = f"{index:064x}"
    return SourceLibraryEntry(
        source_id=f"src_{index:03d}",
        title=f"Sample Source {index}",
        path=Path(f"workspace/sample_{index:03d}.md"),
        content_hash=digest,
        logical_hash=digest,
        original_timestamp=ts,
        processed_timestamp=ts,
        original_source_location=f"https://example.org/src/{index}",
        original_content_type="text/markdown",
        author="Ada Lovelace",
        tags=("sample",),
        linked_notebooks=(),
        word_count=42 + index,
    )


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# --- Scenarios ---


@scenario(
    FEATURE_FILE,
    "Dark mode outline and outline_variant meet WCAG contrast and light mode sanity passes",
)
def test_dark_and_light_theme_contrast_snapshots() -> None:
    """Verify dark-mode outline/outline_variant WCAG ratios and light-mode sanity."""


@scenario(
    FEATURE_FILE,
    "Add and Sync Wizard Step 1 and Step 3 provide SPACING_XL bottom scroll clearance",
)
def test_wizard_step1_and_step3_bottom_scroll_clearance() -> None:
    """Verify Step 1 and Step 3 bottom padding uses SPACING_XL inside scrollable columns."""


@scenario(
    FEATURE_FILE,
    "Add and Sync Wizard renders a single compact error card at 960x640",
)
def test_wizard_compact_960x640_single_error_card() -> None:
    """Verify compact 960x640 single error card layout with no duplicate error surface."""


@scenario(
    FEATURE_FILE,
    "Settings and Tools desktop folder path fields are 380px wide and non-wrapping",
)
def test_settings_tools_desktop_path_field_widths() -> None:
    """Verify folder path fields are 380px wide on desktop and resize cleanly for mobile."""


@scenario(
    FEATURE_FILE,
    "Source Library exposes empty-library CTA, pagination controls, and Refresh semantics",
)
def test_source_library_empty_cta_pagination_and_semantics() -> None:
    """Verify empty-library CTA, pagination state transitions, and Semantics wrappers."""


# --- Scenario 1: Theme Contrast ---


@given("the centralized Material 3 light and dark theme builders and semantic palettes")
def given_themes_and_palettes(ctx: dict[str, Any]) -> None:
    ctx["dark_theme"] = build_dark_theme()
    ctx["light_theme"] = build_light_theme()
    ctx["dark_palette"] = get_semantic_palette(is_dark=True)
    ctx["light_palette"] = get_semantic_palette(is_dark=False)


@when("WCAG relative luminance contrast ratios are computed for outline and semantic tokens")
def when_compute_contrast_ratios(ctx: dict[str, Any]) -> None:
    dark_cs = ctx["dark_theme"].color_scheme
    dark_palette = ctx["dark_palette"]
    light_palette = ctx["light_palette"]
    assert dark_cs is not None
    assert isinstance(dark_cs.outline, str)
    assert isinstance(dark_cs.outline_variant, str)

    ctx["dark_outline_vs_bg"] = _contrast_ratio(dark_cs.outline, _DARK_BG_SLATE_900)
    ctx["dark_outline_vs_surface"] = _contrast_ratio(
        dark_cs.outline, dark_palette.surface_container
    )
    ctx["dark_outline_variant_vs_bg"] = _contrast_ratio(dark_cs.outline_variant, _DARK_BG_SLATE_900)
    ctx["dark_outline_variant_vs_surface"] = _contrast_ratio(
        dark_cs.outline_variant, dark_palette.surface_container
    )
    ctx["light_on_surface_vs_surface"] = _contrast_ratio(
        light_palette.on_surface, light_palette.surface_container
    )
    ctx["light_variant_vs_surface"] = _contrast_ratio(
        light_palette.on_surface_variant, light_palette.surface_container
    )
    ctx["light_semantic_pairs"] = {
        "success": _contrast_ratio(light_palette.success, light_palette.success_bg),
        "warning": _contrast_ratio(light_palette.warning, light_palette.warning_bg),
        "error": _contrast_ratio(light_palette.error, light_palette.error_bg),
        "info": _contrast_ratio(light_palette.info, light_palette.info_bg),
    }


@then("dark mode outline meets at least 4.5 to 1 contrast against dark slate surfaces")
def then_dark_outline_contrast(ctx: dict[str, Any]) -> None:
    assert ctx["dark_outline_vs_bg"] >= 4.5, (
        f"dark outline vs {_DARK_BG_SLATE_900} was {ctx['dark_outline_vs_bg']:.2f}"
    )
    assert ctx["dark_outline_vs_surface"] >= 4.5, (
        f"dark outline vs surface_container was {ctx['dark_outline_vs_surface']:.2f}"
    )


@then(
    "dark mode outline_variant meets at least 3.0 to 1 non-text contrast "
    "against dark slate surfaces"
)
def then_dark_outline_variant_contrast(ctx: dict[str, Any]) -> None:
    assert ctx["dark_outline_variant_vs_bg"] >= 3.0, (
        f"dark outline_variant vs {_DARK_BG_SLATE_900} was {ctx['dark_outline_variant_vs_bg']:.2f}"
    )
    assert ctx["dark_outline_variant_vs_surface"] >= 3.0, (
        "dark outline_variant vs surface_container was "
        f"{ctx['dark_outline_variant_vs_surface']:.2f}"
    )


@then("light mode semantic tokens meet contrast sanity checks with matching scrollbar visibility")
def then_light_mode_sanity(ctx: dict[str, Any]) -> None:
    assert ctx["light_on_surface_vs_surface"] >= 4.5
    assert ctx["light_variant_vs_surface"] >= 4.5
    for name, ratio in ctx["light_semantic_pairs"].items():
        assert ratio >= 4.5, f"light {name} contrast ratio was {ratio:.2f}"
    assert ctx["light_theme"].color_scheme_seed == ft.Colors.BLUE
    assert ctx["dark_theme"].color_scheme_seed == ft.Colors.BLUE
    assert ctx["light_theme"].scrollbar_theme.thumb_visibility is True
    assert ctx["dark_theme"].scrollbar_theme.thumb_visibility is True


# --- Scenario 2: AddSyncWizard Step 1 & Step 3 Scroll Clearance ---


@given("a headless AddSyncWizardView mounted on a desktop Flet session")
def given_wizard_desktop(tmp_path: Path, ctx: dict[str, Any]) -> None:
    sess, app = _build_app(tmp_path, width=1280, height=800, form_factor="DESKTOP")
    ctx["session"] = sess
    ctx["app"] = app
    ctx["wizard"] = AddSyncWizardView(app)


@when("Step 1 and Step 3 screens are built")
def when_wizard_steps_built(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    ctx["step1_root"] = wizard._build_screen1()  # noqa: SLF001
    ctx["step3_root"] = wizard._build_screen3()  # noqa: SLF001


@then(
    "Step 1 wraps its final candidate list container with SPACING_XL bottom padding "
    "inside a scrollable column"
)
def then_step1_bottom_clearance(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    scroll_cols = _find_scrollable_columns(ctx["step1_root"])
    assert scroll_cols, "Step 1 must contain a scrollable Column"
    scroll_col = scroll_cols[0]
    assert scroll_col.expand is True
    last_ctrl = scroll_col.controls[-1]
    assert isinstance(last_ctrl, ft.Container)
    assert last_ctrl.content is wizard._candidate_container  # noqa: SLF001
    assert last_ctrl.padding == ft.Padding.only(bottom=SPACING_XL)


@then(
    "Step 3 wraps its final Auto-Update Background Schedule card with SPACING_XL bottom padding "
    "inside a scrollable column"
)
def then_step3_bottom_clearance(ctx: dict[str, Any]) -> None:
    scroll_cols = _find_scrollable_columns(ctx["step3_root"])
    assert scroll_cols, "Step 3 must contain a scrollable Column"
    scroll_col = scroll_cols[0]
    assert scroll_col.expand is True
    last_ctrl = scroll_col.controls[-1]
    assert isinstance(last_ctrl, ft.Container)
    assert isinstance(last_ctrl.content, ft.Card)
    assert last_ctrl.padding == ft.Padding.only(bottom=SPACING_XL)
    card_texts = [
        node.value for node in _walk_controls(last_ctrl) if isinstance(node, ft.Text) and node.value
    ]
    assert "Auto-Update Background Schedule" in card_texts


# --- Scenario 3: AddSyncWizard Compact 960x640 Error Card ---


@given("a headless AddSyncWizardView mounted on a compact 960x640 Flet session")
def given_wizard_compact(tmp_path: Path, ctx: dict[str, Any]) -> None:
    sess, app = _build_app(tmp_path, width=960, height=640, form_factor="DESKTOP")
    wizard = AddSyncWizardView(app)
    ctx["session"] = sess
    ctx["app"] = app
    ctx["wizard"] = wizard
    ctx["wizard_root"] = wizard.build()


@when("a runtime error is recorded through record_error")
def when_record_error(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard.record_error(RuntimeError("Simulated compact viewport disk error"))


@then(
    "the wizard displays a single compact error card with zero margin and dense technical details"
)
def then_single_compact_error_card(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    err_container = wizard._error_card_container  # noqa: SLF001
    assert err_container.visible is True
    card = err_container.content
    assert isinstance(card, ft.Card)
    assert card.margin == 0

    body_container = card.content
    assert isinstance(body_container, ft.Container)
    assert body_container.padding == ft.Padding.symmetric(horizontal=SPACING_M, vertical=SPACING_S)

    body_col = body_container.content
    assert isinstance(body_col, ft.Column)
    assert body_col.spacing == SPACING_XS

    tiles = [n for n in _walk_controls(card) if isinstance(n, ft.ExpansionTile)]
    assert len(tiles) == 1
    assert tiles[0].dense is True
    assert tiles[0].min_tile_height == 32


@then("no duplicate error card or secondary error icon surface appears in the wizard tree")
def then_no_duplicate_error_surface(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    err_container = wizard._error_card_container  # noqa: SLF001
    all_nodes = _walk_controls(ctx["wizard_root"])
    err_container_refs = [n for n in all_nodes if n is err_container]
    assert len(err_container_refs) == 1
    error_icons = [
        n for n in all_nodes if isinstance(n, ft.Icon) and n.icon == ft.Icons.ERROR_OUTLINE
    ]
    assert len(error_icons) == 1, f"Expected 1 ERROR_OUTLINE icon surface, found {len(error_icons)}"


# --- Scenario 4: SettingsToolsView Folder Path Widths ---


@given("a headless SettingsToolsView mounted on a desktop Flet session")
def given_settings_tools_desktop(tmp_path: Path, ctx: dict[str, Any]) -> None:
    sess, app = _build_app(tmp_path, width=1280, height=800, form_factor="DESKTOP")
    view = SettingsToolsView(app)
    ctx["session"] = sess
    ctx["app"] = app
    ctx["settings_view"] = view


@when("the Setup and Preferences section is inspected across desktop and mobile form factors")
def when_inspect_settings_form_factors(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["settings_view"]
    ctx["desktop_section"] = view._build_setup_section()  # noqa: SLF001
    ctx["desktop_widths"] = {
        "workspace": view.workspace_dir_field.width,
        "state": view.state_dir_field.width,
        "downloads": view.downloads_dir_field.width,
    }
    view.on_form_factor_changed("MOBILE")
    ctx["mobile_widths"] = {
        "workspace": view.workspace_dir_field.width,
        "state": view.state_dir_field.width,
        "downloads": view.downloads_dir_field.width,
    }
    view.on_form_factor_changed("DESKTOP")
    ctx["restored_widths"] = {
        "workspace": view.workspace_dir_field.width,
        "state": view.state_dir_field.width,
        "downloads": view.downloads_dir_field.width,
    }


@then("desktop folder path fields are 380px wide inside non-wrapping rows")
def then_desktop_path_widths(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["settings_view"]
    assert ctx["desktop_widths"] == {
        "workspace": 380,
        "state": 380,
        "downloads": 380,
    }
    target_fields = {
        id(view.workspace_dir_field),
        id(view.state_dir_field),
        id(view.downloads_dir_field),
    }
    matched_rows = [
        node
        for node in _walk_controls(ctx["desktop_section"])
        if isinstance(node, ft.Row) and any(id(c) in target_fields for c in node.controls)
    ]
    assert len(matched_rows) == 3
    for row in matched_rows:
        assert row.wrap is False
        assert row.run_spacing == 0


@then(
    "switching to mobile resizes folder path fields to 240px and restoring desktop returns "
    "them to 380px"
)
def then_responsive_path_widths(ctx: dict[str, Any]) -> None:
    assert ctx["mobile_widths"] == {
        "workspace": 240,
        "state": 240,
        "downloads": 240,
    }
    assert ctx["restored_widths"] == {
        "workspace": 380,
        "state": 380,
        "downloads": 380,
    }


# --- Scenario 5: SourceLibraryView Empty CTA, Pagination, Semantics ---


@given("a headless SourceLibraryView mounted on a desktop Flet session")
def given_source_library_desktop(tmp_path: Path, ctx: dict[str, Any]) -> None:
    sess, app = _build_app(tmp_path, width=1280, height=800, form_factor="DESKTOP")
    view = SourceLibraryView(app)
    ctx["session"] = sess
    ctx["app"] = app
    ctx["library_view"] = view
    ctx["library_root"] = view.build()


@when("the library is rendered empty and then populated beyond one page")
def when_library_empty_then_paginated(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["library_view"]
    view._entries = []  # noqa: SLF001
    view.apply_filters()
    ctx["empty_state"] = {
        "zero_visible": view._zero_match_container.visible,  # noqa: SLF001
        "cta_visible": view._go_to_add_sync_btn.visible,  # noqa: SLF001
        "cta_text": view._go_to_add_sync_btn.content,  # noqa: SLF001
        "hint": view._zero_match_hint_text.value,  # noqa: SLF001
        "pagination_visible": view._pagination_row.visible,  # noqa: SLF001
        "prev_disabled": view._prev_page_btn.disabled,  # noqa: SLF001
        "next_disabled": view._next_page_btn.disabled,  # noqa: SLF001
        "indicator": view._page_indicator_text.value,  # noqa: SLF001
    }

    page_size = view._page_size  # noqa: SLF001
    view._entries = [_make_sample_entry(i) for i in range(page_size + 5)]  # noqa: SLF001
    view.apply_filters()
    ctx["page1_state"] = {
        "cta_visible": view._go_to_add_sync_btn.visible,  # noqa: SLF001
        "pagination_visible": view._pagination_row.visible,  # noqa: SLF001
        "prev_disabled": view._prev_page_btn.disabled,  # noqa: SLF001
        "next_disabled": view._next_page_btn.disabled,  # noqa: SLF001
        "indicator": view._page_indicator_text.value,  # noqa: SLF001
    }
    view._on_next_page_clicked()  # noqa: SLF001
    ctx["page2_state"] = {
        "prev_disabled": view._prev_page_btn.disabled,  # noqa: SLF001
        "next_disabled": view._next_page_btn.disabled,  # noqa: SLF001
        "indicator": view._page_indicator_text.value,  # noqa: SLF001
    }


@then("the empty state shows the Go to Add & Sync Sources button and hides pagination")
def then_empty_state_cta_and_pagination(ctx: dict[str, Any]) -> None:
    st = ctx["empty_state"]
    assert st["zero_visible"] is True
    assert st["cta_visible"] is True
    assert st["cta_text"] == "Go to Add & Sync Sources"
    assert "empty" in str(st["hint"]).lower()
    assert st["pagination_visible"] is False
    assert st["prev_disabled"] is True
    assert st["next_disabled"] is True
    assert st["indicator"] == "Page 1 of 1"


@then("the Refresh Source Library and Reconcile controls are wrapped in Semantics labels")
def then_refresh_and_reconcile_semantics(ctx: dict[str, Any]) -> None:
    semantics_nodes = [
        n for n in _walk_controls(ctx["library_root"]) if isinstance(n, ft.Semantics)
    ]
    labels_to_content = {n.label: n.content for n in semantics_nodes if n.label}
    assert "Refresh Source Library" in labels_to_content
    refresh_ctrl = labels_to_content["Refresh Source Library"]
    assert isinstance(refresh_ctrl, ft.IconButton)
    assert refresh_ctrl.icon == ft.Icons.REFRESH
    assert refresh_ctrl.tooltip == "Refresh Source Library"

    assert "Reconcile pending deletions" in labels_to_content
    reconcile_ctrl = labels_to_content["Reconcile pending deletions"]
    assert reconcile_ctrl is ctx["library_view"]._reconcile_btn  # noqa: SLF001


@then(
    "populating more than one page reveals pagination controls and advances page indicators "
    "accurately"
)
def then_pagination_advances(ctx: dict[str, Any]) -> None:
    p1 = ctx["page1_state"]
    assert p1["cta_visible"] is False
    assert p1["pagination_visible"] is True
    assert p1["prev_disabled"] is True
    assert p1["next_disabled"] is False
    assert p1["indicator"] == "Page 1 of 2"

    p2 = ctx["page2_state"]
    assert p2["prev_disabled"] is False
    assert p2["next_disabled"] is True
    assert p2["indicator"] == "Page 2 of 2"
