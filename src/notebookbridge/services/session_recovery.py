import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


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


class SessionRecoveryEngine:
    def __init__(self, file_path: Path | str) -> None:
        self.file_path = Path(file_path)

    def persist(self, checkpoint: SessionCheckpoint) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.file_path.with_suffix(f".tmp.{os.urandom(4).hex()}")
        data = asdict(checkpoint)
        with tmp_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        try:
            tmp_path.replace(self.file_path)
        except OSError:
            time.sleep(0.05)
            tmp_path.replace(self.file_path)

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
                with self.file_path.open(encoding="utf-8") as f:
                    data = json.load(f)
                break
            except (json.JSONDecodeError, KeyError):
                self.purge_checkpoint()
                return None
            except OSError:
                if attempt == max_attempts - 1:
                    return None
                time.sleep(0.1)

        if data is None:
            return None

        started_at = data.get("started_at", time.time())
        ttl_timestamp = data.get("ttl_timestamp")
        if ttl_timestamp is None or ttl_timestamp <= 0.0:
            ttl_timestamp = started_at + 86400.0

        return SessionCheckpoint(
            session_id=data["session_id"],
            config_hash=data.get("config_hash", ""),
            started_at=started_at,
            current_step=data["current_step"],
            completed_source_ids=data.get("completed_source_ids", []),
            in_flight_source_id=data.get("in_flight_source_id"),
            ttl_timestamp=ttl_timestamp,
        )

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
