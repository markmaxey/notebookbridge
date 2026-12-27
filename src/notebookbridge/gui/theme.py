"""Centralized Material 3 theme system, spacing scale, and semantic color tokens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import flet as ft

THEME_MODES: Final[tuple[str, ...]] = ("system", "light", "dark")
SPACING_XS: Final[int] = 4
SPACING_S: Final[int] = 8
SPACING_M: Final[int] = 16
SPACING_L: Final[int] = 24
SPACING_XL: Final[int] = 32
MAX_CONTENT_WIDTH: Final[int] = 960


@dataclass(frozen=True)
class SemanticPalette:
    """WCAG AA-compliant semantic tokens for status states and surfaces."""

    is_dark: bool
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    error: str
    error_bg: str
    info: str
    info_bg: str
    surface_container: str
    on_surface: str
    on_surface_variant: str


_LIGHT_PALETTE: Final[SemanticPalette] = SemanticPalette(
    is_dark=False,
    success="#15803d",
    success_bg="#f0fdf4",
    warning="#b45309",
    warning_bg="#fffbeb",
    error="#b91c1c",
    error_bg="#fef2f2",
    info="#1d4ed8",
    info_bg="#eff6ff",
    surface_container="#f1f5f9",
    on_surface="#0f172a",
    on_surface_variant="#475569",
)

_DARK_PALETTE: Final[SemanticPalette] = SemanticPalette(
    is_dark=True,
    success="#86efac",
    success_bg="#14532d",
    warning="#fde047",
    warning_bg="#78350f",
    error="#fca5a5",
    error_bg="#7f1d1d",
    info="#93c5fd",
    info_bg="#1e3a8a",
    surface_container="#1e293b",
    on_surface="#f8fafc",
    on_surface_variant="#94a3b8",
)


def get_semantic_palette(is_dark: bool) -> SemanticPalette:  # noqa: FBT001
    """Return WCAG AA-compliant SemanticPalette for light or dark mode."""
    return _DARK_PALETTE if is_dark else _LIGHT_PALETTE


def resolve_is_dark(page: Any = None, config: Any = None) -> bool:  # noqa: ANN401
    """Determine whether active theme renders dark surfaces."""
    if page is not None:
        theme_mode = getattr(page, "theme_mode", None)
        if theme_mode == ft.ThemeMode.DARK:
            return True
        if theme_mode == ft.ThemeMode.LIGHT:
            return False
        if theme_mode == ft.ThemeMode.SYSTEM:
            brightness = getattr(page, "platform_brightness", None)
            if brightness == ft.Brightness.DARK:
                return True
            if brightness == ft.Brightness.LIGHT:
                return False
    return bool(
        config is not None and str(getattr(config, "theme_mode", "")).strip().lower() == "dark"
    )


def resolve_flet_theme_mode(mode: str) -> ft.ThemeMode:
    """Map string theme mode to Flet ThemeMode enum."""
    mode_lower = mode.strip().lower()
    if mode_lower == "light":
        return ft.ThemeMode.LIGHT
    if mode_lower == "dark":
        return ft.ThemeMode.DARK
    return ft.ThemeMode.SYSTEM


def with_semantics(
    label: str,
    control: ft.Control,
    *,
    expand: bool | int | None = None,
) -> ft.Semantics:
    """Wrap a Flet control in ft.Semantics, preserving flex expansion for Row/Column layouts."""
    resolved_expand = expand
    if resolved_expand is None:
        inner_expand = getattr(control, "expand", None)
        if inner_expand:
            resolved_expand = inner_expand
    return ft.Semantics(label=label, content=control, expand=resolved_expand)


def build_light_theme() -> ft.Theme:
    """Construct Material 3 light theme definition with seeded color scheme."""
    return ft.Theme(
        color_scheme_seed=ft.Colors.BLUE,
        color_scheme=ft.ColorScheme(
            surface=ft.Colors.SURFACE,
            on_surface=ft.Colors.ON_SURFACE,
            on_surface_variant=ft.Colors.ON_SURFACE_VARIANT,
            primary=ft.Colors.PRIMARY,
            primary_container=ft.Colors.PRIMARY_CONTAINER,
            error=ft.Colors.ERROR,
            error_container=ft.Colors.ERROR_CONTAINER,
        ),
        scrollbar_theme=ft.ScrollbarTheme(thumb_visibility=True),
    )


def build_dark_theme() -> ft.Theme:
    """Construct Material 3 dark theme definition with seeded color scheme."""
    return ft.Theme(
        color_scheme_seed=ft.Colors.BLUE,
        color_scheme=ft.ColorScheme(
            surface=ft.Colors.SURFACE,
            on_surface=ft.Colors.ON_SURFACE,
            on_surface_variant=ft.Colors.ON_SURFACE_VARIANT,
            outline="#94a3b8",
            outline_variant="#64748b",
            primary=ft.Colors.PRIMARY,
            primary_container=ft.Colors.PRIMARY_CONTAINER,
            error=ft.Colors.ERROR,
            error_container=ft.Colors.ERROR_CONTAINER,
        ),
        scrollbar_theme=ft.ScrollbarTheme(thumb_visibility=True),
    )
