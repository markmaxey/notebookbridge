"""Application configuration aggregate and atomic persistence store."""

from __future__ import annotations

import json
import logging
import os
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

import platformdirs

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.exceptions import StateError

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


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
    env_path = os.environ.get("NOTEBOOKBRIDGE_CONFIG_PATH", "").strip()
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


def _coerce_str(value: Any) -> str:  # noqa: ANN401
    """Return string value or empty string for None/non-string inputs."""
    return value if isinstance(value, str) else ""


def _coerce_dir(value: Any, default_fn: Callable[[], str]) -> str:  # noqa: ANN401
    """Return non-blank string directory path or fall back to default factory."""
    if isinstance(value, str) and value.strip():
        return value
    return default_fn()


@dataclass
class AppConfig:
    """Application-level configuration model persisted to config.json."""

    schema_version: int = 2
    profile_name: str = ""
    workspace_dir: str = field(default_factory=_default_workspace_dir)
    state_dir: str = field(default_factory=_default_state_dir)
    downloads_dir: str = field(default_factory=_default_downloads_dir)
    obsidian_vault_dir: str = ""
    cloud_backup_dir: str = ""
    target_endpoint: str = ""
    primary_email: str = ""
    theme_mode: str = "system"
    preferred_browser: str = "auto"
    gemini_api_key: str = ""
    whisper_model_size: Literal["base", "small", "medium"] = "base"

    def to_dict(self) -> dict[str, Any]:
        """Convert AppConfig to dictionary for JSON persistence."""
        return {
            "schema_version": self.schema_version,
            "profile_name": self.profile_name,
            "workspace_dir": self.workspace_dir,
            "state_dir": self.state_dir,
            "downloads_dir": self.downloads_dir,
            "obsidian_vault_dir": self.obsidian_vault_dir,
            "cloud_backup_dir": self.cloud_backup_dir,
            "target_endpoint": self.target_endpoint,
            "primary_email": self.primary_email,
            "theme_mode": self.theme_mode,
            "preferred_browser": self.preferred_browser,
            "gemini_api_key": self.gemini_api_key,
            "whisper_model_size": self.whisper_model_size,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        """Create AppConfig aggregate from dictionary, ignoring legacy keys."""
        theme_val = data.get("theme_mode")
        theme_raw = theme_val.strip().lower() if isinstance(theme_val, str) else "system"
        theme_mode = theme_raw if theme_raw in {"system", "light", "dark"} else "system"
        browser_val = data.get("preferred_browser")
        browser_raw = browser_val.strip().lower() if isinstance(browser_val, str) else "auto"
        preferred_browser = browser_raw if browser_raw in {"auto", "chrome", "msedge"} else "auto"
        gemini_raw = data.get("gemini_api_key")
        gemini_api_key = gemini_raw.strip() if isinstance(gemini_raw, str) else ""
        whisper_raw = data.get("whisper_model_size")
        whisper_norm = whisper_raw.strip().lower() if isinstance(whisper_raw, str) else "base"
        whisper_model_size: Literal["base", "small", "medium"]
        if whisper_norm == "small":
            whisper_model_size = "small"
        elif whisper_norm == "medium":
            whisper_model_size = "medium"
        else:
            whisper_model_size = "base"
        raw_schema = data.get("schema_version", 2)
        schema_version = 2
        if isinstance(raw_schema, int) and not isinstance(raw_schema, bool):
            if raw_schema >= 1:
                schema_version = raw_schema
        elif isinstance(raw_schema, str):
            stripped_schema = raw_schema.strip()
            if stripped_schema.isdigit():
                parsed_schema = int(stripped_schema)
                if parsed_schema >= 1:
                    schema_version = parsed_schema
        return cls(
            schema_version=schema_version,
            profile_name=_coerce_str(data.get("profile_name")),
            workspace_dir=_coerce_dir(data.get("workspace_dir"), _default_workspace_dir),
            state_dir=_coerce_dir(data.get("state_dir"), _default_state_dir),
            downloads_dir=_coerce_dir(data.get("downloads_dir"), _default_downloads_dir),
            obsidian_vault_dir=_coerce_str(data.get("obsidian_vault_dir")),
            cloud_backup_dir=_coerce_str(data.get("cloud_backup_dir")),
            target_endpoint=_coerce_str(data.get("target_endpoint")),
            primary_email=_coerce_str(data.get("primary_email")),
            theme_mode=theme_mode,
            preferred_browser=preferred_browser,
            gemini_api_key=gemini_api_key,
            whisper_model_size=whisper_model_size,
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
        if self.config_path.is_dir():
            msg = f"AppConfig path at {self.config_path} is a directory, not a file."
            raise StateError(msg)

        try:
            with self.config_path.open(encoding="utf-8-sig") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
            msg = f"AppConfig file at {self.config_path} is corrupted or invalid JSON: {exc}"
            raise StateError(msg) from exc
        except IsADirectoryError as exc:
            msg = f"AppConfig path at {self.config_path} is a directory, not a file."
            raise StateError(msg) from exc
        except OSError as exc:
            logger.warning("Failed to read AppConfig at %s: %s", self.config_path, exc)
            return AppConfig()

        if not isinstance(data, dict):
            logger.warning(
                "AppConfig at %s has non-object JSON root (%s); falling back to defaults.",
                self.config_path,
                type(data).__name__,
            )
            return AppConfig()

        try:
            return AppConfig.from_dict(data)
        except (ValueError, TypeError) as exc:
            logger.warning(
                "AppConfig at %s has invalid field values (%s); falling back to defaults.",
                self.config_path,
                exc,
            )
            return AppConfig()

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
        if not path_str or not path_str.strip():
            return False
        p = Path(path_str).expanduser()
        try:
            if not p.exists():
                p.mkdir(parents=True, exist_ok=True)
            if not p.is_dir():
                return False
            return os.access(p, os.W_OK)
        except OSError:
            return False

    def are_configured_paths_writable(self) -> bool:
        """Auto-initialize configured storage directories and verify write access."""
        try:
            config = self.load()
        except (OSError, StateError, ValueError, TypeError):
            return False

        paths = [config.workspace_dir, config.state_dir, config.downloads_dir]
        return all(self._is_dir_writable(p) for p in paths)

    def reset_non_destructive(self) -> AppConfig:
        """Reset config.json without touching state.json or notebooks/."""
        current = self.load()
        reset_config = AppConfig(
            schema_version=current.schema_version,
            profile_name="",
            workspace_dir=current.workspace_dir,
            state_dir=current.state_dir,
            downloads_dir=current.downloads_dir,
            obsidian_vault_dir="",
            cloud_backup_dir="",
            target_endpoint="",
            primary_email="",
            theme_mode=current.theme_mode,
        )
        self.save(reset_config)
        return reset_config
