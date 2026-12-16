"""Application configuration aggregate and atomic persistence store."""

from __future__ import annotations

import json
import os
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import platformdirs

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.exceptions import StateError


def resolve_default_storage_roots() -> tuple[Path, Path, Path]:
    """Resolve default (workspace_dir, state_dir, downloads_dir) paths.

    If ~/.notebookbridge exists and contains any of config.json, workspace, or state,
    preserve ~/.notebookbridge for backward compatibility.
    Otherwise, resolve using platformdirs:
    - workspace_dir: Path(platformdirs.user_data_dir("NotebookBridge")) / "workspace"
    - state_dir: Path(platformdirs.user_data_dir("NotebookBridge")) / "state"
    - downloads_dir: Path(platformdirs.user_downloads_dir()) / "NotebookBridge"
    """
    legacy_base = Path.home() / ".notebookbridge"
    if legacy_base.exists() and any(
        (legacy_base / item).exists() for item in ("config.json", "workspace", "state")
    ):
        return (
            legacy_base / "workspace",
            legacy_base / "state",
            legacy_base / "downloads",
        )

    user_data = Path(platformdirs.user_data_dir("NotebookBridge"))
    downloads = Path(platformdirs.user_downloads_dir()) / "NotebookBridge"
    return (user_data / "workspace", user_data / "state", downloads)


def _default_workspace_dir() -> str:
    return str(resolve_default_storage_roots()[0])


def _default_state_dir() -> str:
    return str(resolve_default_storage_roots()[1])


def _default_downloads_dir() -> str:
    return str(resolve_default_storage_roots()[2])


def default_config_path() -> Path:
    """Return configured or default config.json path."""
    env_path = os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH")
    if env_path:
        return Path(env_path).expanduser().resolve()
    legacy_base = Path.home() / ".notebookbridge"
    if legacy_base.exists() and any(
        (legacy_base / item).exists() for item in ("config.json", "workspace", "state")
    ):
        return (legacy_base / "config.json").resolve()
    user_data = Path(platformdirs.user_data_dir("NotebookBridge"))
    return (user_data / "config.json").resolve()


_replace_with_retry = atomic_replace_with_retry


@dataclass
class AppConfig:
    """Application-level configuration model persisted to config.json."""

    schema_version: int = 2
    setup_completed: bool = False
    profile_name: str = ""
    workspace_dir: str = field(default_factory=_default_workspace_dir)
    state_dir: str = field(default_factory=_default_state_dir)
    downloads_dir: str = field(default_factory=_default_downloads_dir)
    default_export_target: str = "disk_only"
    obsidian_vault_dir: str = ""
    cloud_backup_dir: str = ""
    target_endpoint: str = ""
    primary_email: str = ""
    theme_mode: str = "system"

    def to_dict(self) -> dict[str, Any]:
        """Convert AppConfig to dictionary for JSON persistence."""
        return {
            "schema_version": self.schema_version,
            "setup_completed": self.setup_completed,
            "profile_name": self.profile_name,
            "workspace_dir": self.workspace_dir,
            "state_dir": self.state_dir,
            "downloads_dir": self.downloads_dir,
            "default_export_target": self.default_export_target,
            "obsidian_vault_dir": self.obsidian_vault_dir,
            "cloud_backup_dir": self.cloud_backup_dir,
            "target_endpoint": self.target_endpoint,
            "primary_email": self.primary_email,
            "theme_mode": self.theme_mode,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        """Create AppConfig aggregate from dictionary."""
        theme_raw = str(data.get("theme_mode", "system")).strip().lower()
        theme_mode = theme_raw if theme_raw in {"system", "light", "dark"} else "system"
        return cls(
            schema_version=int(data.get("schema_version", 2)),
            setup_completed=bool(data.get("setup_completed", False)),
            profile_name=str(data.get("profile_name", "")),
            workspace_dir=str(data.get("workspace_dir") or _default_workspace_dir()),
            state_dir=str(data.get("state_dir") or _default_state_dir()),
            downloads_dir=str(data.get("downloads_dir") or _default_downloads_dir()),
            default_export_target=str(data.get("default_export_target", "disk_only")),
            obsidian_vault_dir=str(data.get("obsidian_vault_dir", "")),
            cloud_backup_dir=str(data.get("cloud_backup_dir", "")),
            target_endpoint=str(data.get("target_endpoint", "")),
            primary_email=str(data.get("primary_email", "")),
            theme_mode=theme_mode,
        )


class AppConfigStore:
    """Atomic file-backed persistence store for AppConfig."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        if config_path is not None:
            self.config_path = Path(config_path).expanduser().resolve()
        else:
            self.config_path = default_config_path()

    def load(self) -> AppConfig:
        """Load and return current AppConfig aggregate from config.json."""
        if not self.config_path.exists():
            return AppConfig()

        try:
            with self.config_path.open(encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            msg = f"AppConfig file at {self.config_path} is corrupted or invalid JSON: {exc}"
            raise StateError(msg) from exc
        except OSError:
            return AppConfig()

        if not isinstance(data, dict):
            return AppConfig()

        return AppConfig.from_dict(data)

    def save(self, config: AppConfig) -> Path:
        """Persist AppConfig aggregate atomically via temporary file replacement."""
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        data = config.to_dict()

        temp_path = self.config_path.parent / f"{self.config_path.name}.tmp.{uuid4().hex}"
        try:
            with temp_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            _replace_with_retry(temp_path, self.config_path)
        finally:
            if temp_path.exists():
                with suppress(OSError):
                    temp_path.unlink()
        return self.config_path

    @staticmethod
    def _is_dir_writable(path_str: str) -> bool:
        if not path_str:
            return False
        p = Path(path_str).expanduser()
        try:
            if not p.exists():
                p.mkdir(parents=True, exist_ok=True)
            return os.access(p, os.W_OK)
        except OSError:
            return False

    def are_configured_paths_writable(self) -> bool:
        """Auto-initialize configured storage directories and verify write access."""
        try:
            config = self.load()
        except (OSError, StateError):
            return False

        paths = [config.workspace_dir, config.state_dir, config.downloads_dir]
        return all(self._is_dir_writable(p) for p in paths)

    def is_setup_complete_and_writable(self) -> bool:
        """Check if setup_completed is True and required storage paths are writable."""
        if not self.config_path.exists():
            return False

        try:
            config = self.load()
        except (OSError, StateError):
            return False

        if not config.setup_completed:
            return False

        return self.are_configured_paths_writable()

    def reset_non_destructive(self) -> AppConfig:
        """Reset config.json (setup_completed=False) without touching state.json or notebooks/."""
        current = self.load()
        reset_config = AppConfig(
            schema_version=current.schema_version,
            setup_completed=False,
            profile_name="",
            workspace_dir=current.workspace_dir,
            state_dir=current.state_dir,
            downloads_dir=current.downloads_dir,
            default_export_target="disk_only",
            obsidian_vault_dir="",
            cloud_backup_dir="",
            target_endpoint="",
            primary_email="",
            theme_mode=current.theme_mode,
        )
        self.save(reset_config)
        return reset_config
