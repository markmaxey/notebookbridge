import hashlib
import json
import math
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry


@dataclass
class SessionCheckpoint:
    session_id: str
    config_hash: str
    started_at: float
    current_step: str
    completed_source_ids: list[str] = field(default_factory=list)
    in_flight_source_id: str | None = None
    ttl_timestamp: float = field(default_factory=lambda: time.time() + 86400.0)

    def is_expired(self, now: float | None = None) -> bool:
        current_time = now if now is not None else time.time()
        return current_time > self.ttl_timestamp


def _compute_config_hash(config_data: dict[str, Any]) -> str:
    canonical_json = json.dumps(config_data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _parse_finite_float(raw: object) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, int | float):
        return None
    value = float(raw)
    return value if math.isfinite(value) else None


def _parse_checkpoint(data: object) -> SessionCheckpoint | None:
    """Validate and construct a SessionCheckpoint from parsed JSON, or return None."""
    if not isinstance(data, dict):
        return None
    session_id = data.get("session_id")
    current_step = data.get("current_step")
    started_at = _parse_finite_float(data.get("started_at", time.time()))
    if not isinstance(session_id, str) or not isinstance(current_step, str) or started_at is None:
        return None

    ttl_raw = data.get("ttl_timestamp")
    if ttl_raw is None:
        ttl_timestamp = started_at + 86400.0
    else:
        parsed_ttl = _parse_finite_float(ttl_raw)
        if parsed_ttl is None:
            return None
        ttl_timestamp = parsed_ttl if parsed_ttl > 0.0 else started_at + 86400.0

    config_hash = data.get("config_hash", "")
    completed_raw = data.get("completed_source_ids", [])
    in_flight_raw = data.get("in_flight_source_id")
    if (
        not isinstance(config_hash, str)
        or not isinstance(completed_raw, list)
        or not all(isinstance(s, str) for s in completed_raw)
        or (in_flight_raw is not None and not isinstance(in_flight_raw, str))
    ):
        return None

    return SessionCheckpoint(
        session_id=session_id,
        config_hash=config_hash,
        started_at=started_at,
        current_step=current_step,
        completed_source_ids=list(completed_raw),
        in_flight_source_id=in_flight_raw,
        ttl_timestamp=ttl_timestamp,
    )


class SessionRecoveryEngine:
    def __init__(self, file_path: Path | str) -> None:
        self.file_path = Path(file_path)

    def persist(self, checkpoint: SessionCheckpoint) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.file_path.with_suffix(f".tmp.{os.urandom(4).hex()}")
        data = asdict(checkpoint)
        try:
            with tmp_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            atomic_replace_with_retry(tmp_path, self.file_path)
        finally:
            tmp_path.unlink(missing_ok=True)

    def create_checkpoint(self, session_id: str, config_data: dict[str, Any]) -> SessionCheckpoint:
        cfg_hash = _compute_config_hash(config_data)
        now = time.time()
        checkpoint = SessionCheckpoint(
            session_id=session_id,
            config_hash=cfg_hash,
            started_at=now,
            current_step="initialized",
            completed_source_ids=[],
            in_flight_source_id=None,
            ttl_timestamp=now + 86400.0,
        )
        self.persist(checkpoint)
        return checkpoint

    def record_progress(
        self, session_id: str, completed_id: str, current_step: str = "parsed"
    ) -> None:
        checkpoint = self.load_checkpoint()
        if checkpoint is None or checkpoint.session_id != session_id:
            now = time.time()
            checkpoint = SessionCheckpoint(
                session_id=session_id,
                config_hash="",
                started_at=now,
                current_step=current_step,
                completed_source_ids=[completed_id],
                ttl_timestamp=now + 86400.0,
            )
        else:
            if completed_id not in checkpoint.completed_source_ids:
                checkpoint.completed_source_ids.append(completed_id)
            checkpoint.current_step = current_step
            checkpoint.in_flight_source_id = None
        self.persist(checkpoint)

    def load_checkpoint(self) -> SessionCheckpoint | None:
        max_attempts = 5
        data: dict[str, Any] | None = None
        for attempt in range(max_attempts):
            if not self.file_path.exists():
                return None
            try:
                with self.file_path.open(encoding="utf-8-sig") as f:
                    data = json.load(f)
                break
            except (json.JSONDecodeError, KeyError, UnicodeDecodeError):
                self.purge_checkpoint()
                return None
            except OSError:
                if attempt == max_attempts - 1:
                    return None
                time.sleep(0.1)

        checkpoint = _parse_checkpoint(data)
        if checkpoint is None:
            self.purge_checkpoint()
        return checkpoint

    def is_resumable(self, config_data: dict[str, Any]) -> bool:
        checkpoint = self.load_checkpoint()
        if checkpoint is None:
            return False
        if checkpoint.is_expired():
            self.purge_checkpoint()
            return False
        expected_hash = _compute_config_hash(config_data)
        if checkpoint.config_hash != expected_hash:
            self.purge_checkpoint()
            return False
        return True

    def purge_checkpoint(self) -> bool:
        if self.file_path.exists():
            try:
                self.file_path.unlink()
            except OSError:
                return False
            else:
                return True
        return False
