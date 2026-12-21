"""NotebookBridge Presets Library."""

import json
from pathlib import Path
from typing import Any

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


class PresetLibrary:
    """Library managing built-in and custom NotebookBridge presets."""

    def __init__(self, presets: dict[str, dict[str, Any]] | None = None) -> None:
        if presets is None:
            self._presets: dict[str, dict[str, Any]] = {
                k: dict(v) for k, v in BUILTIN_PRESETS.items()
            }
        else:
            self._presets = {k: dict(v) for k, v in presets.items()}

    def get_preset(self, name: str) -> dict[str, Any]:
        """Get configuration dictionary for a preset name."""
        if name not in self._presets:
            msg = f"Preset '{name}' not found in library."
            raise KeyError(msg)
        return dict(self._presets[name])

    def list_presets(self) -> list[str]:
        """List all available preset names."""
        return list(self._presets.keys())

    def register_preset(self, name: str, config: dict[str, Any]) -> None:
        """Register or update a preset in the library."""
        preset_config = dict(config)
        if "name" not in preset_config:
            preset_config["name"] = name
        self._presets[name] = preset_config

    def export_preset_json(self, name: str, file_path: Path | str) -> Path:
        """Export preset configuration to a JSON file."""
        preset = self.get_preset(name)
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(preset, indent=2), encoding="utf-8")
        return path

    def import_preset_json(self, file_path: Path | str) -> dict[str, Any]:
        """Import preset configuration from a JSON file and register it."""
        path = Path(file_path)
        if not path.is_file():
            msg = f"Preset file not found: {path}"
            raise FileNotFoundError(msg)
        content = path.read_text(encoding="utf-8")
        config: Any = json.loads(content)
        if not isinstance(config, dict):
            msg = f"Preset file must contain a JSON object: {path}"
            raise ValueError(msg)  # noqa: TRY004
        name = config.get("name") or path.stem
        config["name"] = name
        self.register_preset(name, config)
        return config
