# Implementation Plan: Layer 11.4 Non-Technical Desktop UX: OS Installers & Visual Bookmark Wizard

## Overview
Implement OS installer configuration generator ([desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py)) for desktop packaging (.msi, .dmg, desktop icons) and visual bookmark importer wizard ([bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)) for non-technical users.

## User Requirements & Standards
- BDD standard: Must use Gherkin `.feature` files and `pytest-bdd` step definitions.
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: OS Desktop Installer & Shortcut Generator
- File: [src/notebooklm/gui/desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py)
- Tests: [tests/features/layer11_4_desktop_installer.feature](../../../tests/features/layer11_4_desktop_installer.feature), [tests/step_defs/test_layer11_4_desktop_installer.py](../../../tests/step_defs/test_layer11_4_desktop_installer.py)
- Requirements:
  - Create `DesktopInstallerGenerator` class.
  - Implement `generate_desktop_shortcut()`: creates Linux `.desktop` entry content with icon path and execution command.
  - Implement `generate_wix_msi_spec()`: generates WiX XML configuration string for building Windows `.msi` packages.
  - Implement `generate_dmg_spec()`: generates json/script configuration for `create-dmg` to build macOS `.dmg` disk images.

## Task 2: Visual Bookmark Importer & Setup Wizard Extension
- File: [src/notebooklm/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)
- Tests: [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature), [tests/step_defs/test_layer11_4_bookmark_wizard.py](../../../tests/step_defs/test_layer11_4_bookmark_wizard.py)
- Requirements:
  - Create `BookmarkImporter` class.
  - Implement `parse_html_bookmarks(content: str) -> list[dict]`: parses Netscape HTML format browser bookmark exports (Chrome/Firefox/Safari) into lists of URLs with titles and folder tags.
  - Implement `parse_json_bookmarks(content: str) -> list[dict]`: parses Chrome JSON bookmark files into lists of URLs with titles.
  - Implement `VisualSetupWizard`: provides step-by-step setup guide data for non-technical users to configure credentials and import initial bookmarks into NotebookBridge queues.
