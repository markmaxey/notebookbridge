# NotebookBridge GUI Components

Reusable [Flet](https://flet.dev) `1.1.4` UI components shared across NotebookBridge desktop views.

## Table of Contents

- [Components](#components)
- [Usage](#usage)

## Components

- [bundle_inspector.py](bundle_inspector.py): Shared two-column master-detail **Bundle Inspector** (`BundleInspector`, `BundleSummary`, `BundleFileEntry`, `BundleInspectorState`) used identically in both **Add New Sources** (Screen 3) and **Browse Local Library** re-sync mode.

## Usage

Import reusable controls from `notebookbridge.gui.components` to keep views thin and avoid duplicating layout, selection, or preview logic.
