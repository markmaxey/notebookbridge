# Implementation Plan: Layer 11.8 NotebookBridge Presets Library & Virality Share Engine

## Overview
Implement Presets Library ([src/notebooklm/presets/library.py](../../../src/notebookbridge/presets/library.py)) and Virality Share Engine ([src/notebooklm/presets/virality.py](../../../src/notebookbridge/presets/virality.py)).

## Requirements & Standards
- BDD standard: executable Gherkin `.feature` file ([tests/features/layer11_8_presets_virality.feature](../../../tests/features/layer11_8_presets_virality.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_layer11_8_presets_virality.py](../../../tests/step_defs/test_layer11_8_presets_virality.py)).
- Verification: `uv run pytest`, `uv run ty check`, `uv run ruff check .` must pass.

## Task 1: NotebookBridge Presets Library
- File: [src/notebooklm/presets/library.py](../../../src/notebookbridge/presets/library.py)
- Features:
  - `PresetLibrary`:
    - Built-in presets: `academic_research`, `tech_doc_digest`, `finance_earnings`, `podcast_prep`, `legal_discovery`.
    - `get_preset(name: str) -> dict[str, Any]`
    - `list_presets() -> list[str]`
    - `register_preset(name: str, config: dict[str, Any]) -> None`
    - `export_preset_json(name: str, file_path: Path) -> Path`
    - `import_preset_json(file_path: Path) -> dict[str, Any]`

## Task 2: Virality Share Engine
- File: [src/notebooklm/presets/virality.py](../../../src/notebookbridge/presets/virality.py)
- Features:
  - `ViralityShareEngine`:
    - `generate_share_link(preset_name: str, config: dict[str, Any], base_url: str = "https://notebookbridge.com/share") -> str`
      - Encodes preset configuration into base64 / URL query payload (`notebookbridge://preset?data=...` or HTTPS link).
    - `decode_share_link(share_url: str) -> dict[str, Any]`
      - Decodes and validates shared preset configuration.
    - `generate_social_share_snippet(preset_name: str, share_url: str) -> dict[str, str]`
      - Returns dictionary with `markdown`, `html`, `tweet`, and `badge` snippets ("`![Powered by NotebookBridge`...]").

## Task 3: BDD Test Suite
- Feature: [tests/features/layer11_8_presets_virality.feature](../../../tests/features/layer11_8_presets_virality.feature)
- Step Defs: [tests/step_defs/test_layer11_8_presets_virality.py](../../../tests/step_defs/test_layer11_8_presets_virality.py)
