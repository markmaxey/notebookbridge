---
name: NotebookBridge
description: Task-completion Material 3 desktop utility for clean, lossless knowledge ingestion
colors:
  primary-seed: "#2196f3"
  light-success: "#15803d"
  light-success-bg: "#f0fdf4"
  light-warning: "#b45309"
  light-warning-bg: "#fffbeb"
  light-error: "#b91c1c"
  light-error-bg: "#fef2f2"
  light-info: "#1d4ed8"
  light-info-bg: "#eff6ff"
  light-surface-container: "#f1f5f9"
  light-on-surface: "#0f172a"
  light-on-surface-variant: "#475569"
  dark-success: "#86efac"
  dark-success-bg: "#14532d"
  dark-warning: "#fde047"
  dark-warning-bg: "#78350f"
  dark-error: "#fca5a5"
  dark-error-bg: "#7f1d1d"
  dark-info: "#93c5fd"
  dark-info-bg: "#1e3a8a"
  dark-surface-container: "#1e293b"
  dark-on-surface: "#f8fafc"
  dark-on-surface-variant: "#94a3b8"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  max-content: "960px"
rounded:
  md: "8px"
---

# Design System: NotebookBridge

> Source of truth in code: [src/notebookbridge/gui/theme.py](src/notebookbridge/gui/theme.py) (built on [Flet](https://flet.dev) `1.1.4` Material 3). Mode: **Operate** (task-completion utility).

## Table of Contents

- [Overview](#overview)
- [Colors](#colors)
- [Typography](#typography)
- [Layout](#layout)
- [Elevation & Depth](#elevation--depth)
- [Shapes](#shapes)
- [Components](#components)
- [Do's and Don'ts](#dos-and-donts)

## Overview

**Creative North Star: "The Reliable Workbench"**

NotebookBridge operates strictly in **Operate** mode: users arrive to gather, inspect, clean, compact, or sync knowledge sources accurately and leave. Visual polish shows up as restraint, scanability, predictable control placement, and zero ambiguity across Light and Dark Material 3 themes—never marketing flair, decorative hero sections, or unrequested visual redesigns.

**Key Characteristics:**
- Standard Material 3 controls rendered via Flet `1.1.4` seeded from `ft.Colors.BLUE`
- Dual Light and Dark themes supporting `system`, `light`, and `dark` preference modes
- Strict WCAG AA (`4.5:1`) contrast backed by explicit `SemanticPalette` tokens
- Deterministic `4 / 8 / 16 / 24 / 32px` spacing rhythm and `960px` max content measure

## Colors

A neutral Material 3 blue-seeded system paired with high-contrast semantic status palettes for Light and Dark modes (defined verbatim in [src/notebookbridge/gui/theme.py](src/notebookbridge/gui/theme.py)).

### Primary
- **Material Blue Seed** (`#2196f3` via `ft.Colors.BLUE`): Seeds `ft.ColorScheme` (`primary`, `primary_container`, `surface`, `on_surface`, `on_surface_variant`, `error`, `error_container`) in both Light and Dark themes.

### Semantic Status (Light Mode)
- **Success** (`#15803d` on `#f0fdf4`): Completed syncs, healthy probes, lossless checks.
- **Warning** (`#b45309` on `#fffbeb`): Non-blocking alerts, collision warnings, low-yield PDF notices.
- **Error** (`#b91c1c` on `#fef2f2`): Actionable failures requiring user recovery.
- **Info** (`#1d4ed8` on `#eff6ff`): Neutral guidance banners and informational states.
- **Surface Container / Text** (`#f1f5f9` container, `#0f172a` primary text, `#475569` secondary text).

### Semantic Status (Dark Mode)
- **Success** (`#86efac` on `#14532d`), **Warning** (`#fde047` on `#78350f`), **Error** (`#fca5a5` on `#7f1d1d`), **Info** (`#93c5fd` on `#1e3a8a`).
- **Surface Container / Text** (`#1e293b` container, `#f8fafc` primary text, `#94a3b8` secondary text).

**The No-Hardcoded-Light-Bg Rule.** Never place hardcoded light backgrounds (`AMBER_50`, `RED_50`, `GREEN_50`) over Dark Mode `#121212` neutral surfaces without Dark Mode contrast pairing; prefer `get_semantic_palette(is_dark)` or Material 3 theme-aware tokens (`SURFACE_CONTAINER_LOW`, `ERROR_CONTAINER`, `ON_SURFACE`).

## Typography

NotebookBridge uses the platform Material 3 default typeface provided by Flet `1.1.4` / Flutter without custom webfont dependencies, ensuring native OS crispness and offline `--onedir` packaging parity.

- **Page / View Headers:** Icon (`24px`) paired with concise destination heading.
- **Body / Status Text:** Default Material 3 body sizing (`12–14px` observed in status banners and list metadata).
- **Badge / Metadata Labels:** Compact `11–12px` text with high-contrast semantic foreground/background pairs.

## Layout

- **Content Width:** Capped at `MAX_CONTENT_WIDTH = 960px` (`spacing`: `4 / 8 / 16 / 24 / 32px` via `SPACING_XS`, `SPACING_S`, `SPACING_M`, `SPACING_L`, `SPACING_XL`).
- **Target Viewports:** Verified at both desktop (`1280x720`) and compact (`960x640`) viewports in Light and Dark themes.
- **Scroll Architecture:** Outer bounded `expand=True` host with `scroll=ft.ScrollMode.AUTO` (or `ALWAYS`) on the primary vertical `ft.Column`. Multi-chip filters use `ft.Row(wrap=True)`.
- **Navigation Shell:** 5 primary destinations with a 3-screen wizard for Add & Sync Sources.

## Elevation & Depth

NotebookBridge relies primarily on **flat tonal layering** (`SURFACE_CONTAINER_LOW`, `SURFACE_CONTAINER_HIGHEST`, `SemanticPalette.surface_container`) and thin `1px` semantic borders (`ft.Border.all(1, ...)`) rather than heavy drop shadows. This preserves clarity across Flet's desktop/web CanvasKit rendering and Dark Mode neutral surfaces.

## Shapes

- **Interactive Containers & Cards:** Gently rounded corners (`8px` radius observed in list tiles and semantic banners).
- **Borders:** `1px` outline/semantic borders for standard cards and warning/info panels; `2px` error border for high-severity collision blocks.

## Components

- **Buttons:** Standard Flet `1.1.4` `ft.FilledButton` (primary action), `ft.OutlinedButton` (secondary), and `ft.TextButton` (tertiary/cancel). Never substitute legacy `ft.ElevatedButton`.
- **Inputs:** Full-height (`>= 48px`) `ft.TextField` controls with explicit `label`, `hint_text`, and `on_submit` support. Never place `expand=True` directly inside `ft.Row(wrap=True)`.
- **Progress Indicators:** Explicit `ft.ProgressBar(value=0.0)` on idle, completion, error, and view/notebook switches; indeterminate (`value=None`) strictly while an async task is actively running.
- **Selectable List Rows:** `ft.ListTile` or semantic `ft.Container` with `ink=True`, unique `semantics_label`, and `tooltip`.

## Do's and Don'ts

### Do:
- **Do** use `get_semantic_palette(is_dark)` and the `SPACING_XS`–`SPACING_XL` (`4/8/16/24/32px`) constants from [src/notebookbridge/gui/theme.py](src/notebookbridge/gui/theme.py).
- **Do** verify every new or modified control against Flet `1.1.4` via `flet-mcp` before editing views.
- **Do** assign unique `semantics_label` values to every new or modified interactive control so [Playwright](https://playwright.dev) E2E and screen readers never collide.
- **Do** preserve existing layout identity, working copy, and out-of-scope controls during incremental refinements (**Operate** mode refinement law).

### Don't:
- **Don't** put `expand=True` directly inside `ft.Row(wrap=True)` (collapses `TextField` into a grey box).
- **Don't** leave `ft.ProgressBar(value=None)` spinning on idle, error, or notebook switch states.
- **Don't** introduce Persuade-mode marketing flair, decorative hero banners, or unrequested redesigns of adjacent views.
- **Don't** rebuild entire views on typing/filter updates; update only the targeted mounted control.
