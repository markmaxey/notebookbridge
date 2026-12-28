"""Optional Cloud Sync Gateway and Multi-Account Profile Adapter."""

import os
import shutil
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.utils.cloud_placeholders import is_macos_junk_path


@dataclass
class AccountProfile:
    """Dataclass representing a NotebookLM user account profile."""

    account_id: str
    display_name: str
    archive_dir: Path
    cloud_target_dir: Path | None = None
    sync_enabled: bool = False


@dataclass
class CloudSyncResult:
    """Result summary of a cloud archive synchronization operation."""

    synced_files: list[str] = field(default_factory=list)
    total_bytes: int = 0
    status: str = "IDLE"
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


class CloudSyncGateway:
    """Gateway managing multi-account profile isolation and opt-in cloud sync."""

    def __init__(self) -> None:
        self._profiles: dict[str, AccountProfile] = {}
        self._active_account_id: str | None = None

    def register_profile(self, profile: AccountProfile) -> None:
        """Register a new account profile."""
        self._profiles[profile.account_id] = profile
        if self._active_account_id is None:
            self._active_account_id = profile.account_id

    def get_profile(self, account_id: str) -> AccountProfile:
        """Get account profile by ID."""
        if account_id not in self._profiles:
            msg = f"Account profile '{account_id}' not found."
            raise KeyError(msg)
        return self._profiles[account_id]

    def list_profiles(self) -> list[AccountProfile]:
        """List all registered account profiles."""
        return list(self._profiles.values())

    def switch_active_profile(self, account_id: str) -> AccountProfile:
        """Switch active account profile."""
        profile = self.get_profile(account_id)
        self._active_account_id = account_id
        return profile

    @property
    def active_profile(self) -> AccountProfile | None:
        """Return current active account profile."""
        if self._active_account_id is None:
            return None
        return self._profiles.get(self._active_account_id)

    @staticmethod
    def _atomic_copy_file(src_path: Path, dest_path: Path) -> None:
        """Copy src_path to dest_path atomically via temp file, fsync, and os.replace."""
        temp_path = dest_path.parent / f"{dest_path.name}.tmp.{uuid4().hex}"
        try:
            with src_path.open("rb") as src_handle, temp_path.open("wb") as dst_handle:
                shutil.copyfileobj(src_handle, dst_handle)
                dst_handle.flush()
                os.fsync(dst_handle.fileno())
            with suppress(OSError):
                shutil.copystat(src_path, temp_path)
            atomic_replace_with_retry(temp_path, dest_path)
        finally:
            if temp_path.exists():
                with suppress(OSError):
                    temp_path.unlink()

    def sync_archive_to_cloud(self, account_id: str) -> CloudSyncResult:
        """Perform opt-in cloud archive sync for the specified account profile."""
        profile = self.get_profile(account_id)

        if not profile.sync_enabled or profile.cloud_target_dir is None:
            return CloudSyncResult(
                synced_files=[],
                total_bytes=0,
                status="DISABLED",
            )

        if not profile.archive_dir.exists() or not profile.archive_dir.is_dir():
            return CloudSyncResult(
                synced_files=[],
                total_bytes=0,
                status="NO_ARCHIVE_DIR",
            )

        target_dir = profile.cloud_target_dir
        resolved_archive = profile.archive_dir.resolve()
        resolved_target = target_dir.resolve()
        if resolved_target.is_relative_to(resolved_archive):
            msg = "cloud_target_dir cannot be the same as or inside archive_dir."
            raise ValueError(msg)
        target_dir.mkdir(parents=True, exist_ok=True)

        synced_files: list[str] = []
        total_bytes = 0

        for file_path in profile.archive_dir.rglob("*"):
            if is_macos_junk_path(file_path):
                continue
            if file_path.is_symlink() or not file_path.is_file():
                continue
            real_file = file_path.resolve()
            if not real_file.is_relative_to(resolved_archive):
                continue
            rel_path = file_path.relative_to(profile.archive_dir)
            dest_path = (target_dir / rel_path).resolve()
            if not dest_path.is_relative_to(resolved_target):
                continue
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            self._atomic_copy_file(real_file, dest_path)
            synced_files.append(str(rel_path))
            total_bytes += real_file.stat().st_size

        return CloudSyncResult(
            synced_files=synced_files,
            total_bytes=total_bytes,
            status="SUCCESS",
        )
