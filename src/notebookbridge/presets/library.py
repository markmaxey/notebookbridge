"""NotebookBridge Presets Library."""

import copy
import json
import os
from contextlib import suppress
from pathlib import Path
from typing import Any
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "academic_research": {
        "name": "academic_research",
        "description": "Optimized for scholarly papers, citations, and literature reviews.",
        "boilerplate_clean_level": "high",
        "max_bundle_bytes": 10485760,
        "deduplication_mode": "semantic",
        "target_provider": "notebooklm",
    },
    "tech_doc_digest": {
        "name": "tech_doc_digest",
        "description": "Optimized for technical documentation, code snippets, and API specs.",
        "boilerplate_clean_level": "aggressive",
        "max_bundle_bytes": 5242880,
        "deduplication_mode": "exact",
        "target_provider": "notebooklm",
    },
    "finance_earnings": {
        "name": "finance_earnings",
        "description": "Optimized for financial reports, earnings calls, and balance sheets.",
        "boilerplate_clean_level": "medium",
        "max_bundle_bytes": 15728640,
        "deduplication_mode": "strict",
        "target_provider": "notebooklm",
    },
    "podcast_prep": {
        "name": "podcast_prep",
        "description": "Optimized for podcast outlines, transcripts, and speaker summaries.",
        "boilerplate_clean_level": "standard",
        "max_bundle_bytes": 8388608,
        "deduplication_mode": "fuzzy",
        "target_provider": "notebooklm",
    },
    "legal_discovery": {
        "name": "legal_discovery",
        "description": "Optimized for legal discovery documents, contracts, and case law.",
        "boilerplate_clean_level": "strict",
        "max_bundle_bytes": 20971520,
        "deduplication_mode": "exact",
        "target_provider": "notebooklm",
    },
}


def _validate_preset_name(name: Any) -> str:  # noqa: ANN401
    """Validate preset name is a non-empty string without path traversal characters."""
    if not isinstance(name, str):
        msg = f"Preset name must be a string, got {type(name).__name__}."
        raise ValueError(msg)  # noqa: TRY004
    stripped = name.strip()
    if not stripped:
        msg = "Preset name must not be empty or whitespace-only."
        raise ValueError(msg)
    if "\x00" in name or "/" in name or "\\" in name or stripped in {".", ".."}:
        msg = f"Preset name contains invalid path characters: {name!r}"
        raise ValueError(msg)
    return stripped


class PresetLibrary:
    """Library managing built-in and custom NotebookBridge presets."""

    def __init__(self, presets: dict[str, dict[str, Any]] | None = None) -> None:
        if presets is None:
            self._presets: dict[str, dict[str, Any]] = {
                k: copy.deepcopy(v) for k, v in BUILTIN_PRESETS.items()
            }
        else:
            self._presets = {k: copy.deepcopy(v) for k, v in presets.items()}

    def get_preset(self, name: str) -> dict[str, Any]:
        """Get configuration dictionary for a preset name."""
        if name not in self._presets:
            msg = f"Preset '{name}' not found in library."
            raise KeyError(msg)
        return copy.deepcopy(self._presets[name])

    def list_presets(self) -> list[str]:
        """List all available preset names."""
        return list(self._presets.keys())

    def register_preset(self, name: str, config: dict[str, Any]) -> None:
        """Register or update a preset in the library."""
        valid_name = _validate_preset_name(name)
        if not isinstance(config, dict):
            msg = f"Preset config must be a dict, got {type(config).__name__}."
            raise ValueError(msg)  # noqa: TRY004
        preset_config = copy.deepcopy(config)
        if "name" not in preset_config:
            preset_config["name"] = valid_name
        self._presets[valid_name] = preset_config

    def export_preset_json(self, name: str, file_path: Path | str) -> Path:
        """Export preset configuration to a JSON file atomically."""
        if isinstance(file_path, str) and not file_path.strip():
            msg = "Preset export path must not be empty."
            raise ValueError(msg)
        preset = self.get_preset(name)
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.parent / f"{path.name}.tmp.{uuid4().hex}"
        try:
            with temp_path.open("w", encoding="utf-8") as f:
                json.dump(preset, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            atomic_replace_with_retry(temp_path, path)
        finally:
            if temp_path.exists():
                with suppress(OSError):
                    temp_path.unlink()
        return path

    def import_preset_json(self, file_path: Path | str) -> dict[str, Any]:
        """Import preset configuration from a JSON file and register it."""
        path = Path(file_path)
        if not path.is_file():
            msg = f"Preset file not found: {path}"
            raise FileNotFoundError(msg)
        content = path.read_text(encoding="utf-8-sig")
        config: Any = json.loads(content)
        if not isinstance(config, dict):
            msg = f"Preset file must contain a JSON object: {path}"
            raise ValueError(msg)  # noqa: TRY004
        raw_name = config.get("name")
        if raw_name is None or raw_name == "":
            name = _validate_preset_name(path.stem)
        else:
            name = _validate_preset_name(raw_name)
        config["name"] = name
        self.register_preset(name, config)
        return copy.deepcopy(config)
