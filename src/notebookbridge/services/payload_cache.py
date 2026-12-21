"""Content-Addressed Payload Cache and Fast In-Memory Digest Index."""

import hashlib
import json
import logging
import os
import string
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry

logger = logging.getLogger(__name__)

SHA256_HEX_LENGTH = 64
_HEX_CHARS = frozenset(string.hexdigits)


def _is_valid_digest(digest: str) -> bool:
    """Return True when digest is a valid 64-character hexadecimal SHA-256 string."""
    return (
        isinstance(digest, str)
        and len(digest) == SHA256_HEX_LENGTH
        and all(ch in _HEX_CHARS for ch in digest)
    )


@dataclass
class CacheLookupResult:
    """Dataclass representing the result of a payload cache lookup or processing operation."""

    hit: bool
    cached_result: Any = None
    digest: str = ""
    reparsed: bool = False
    invalidated: bool = False


class PayloadCache:
    """Content-Addressed Payload Cache with in-memory digest index and disk-backed store.

    Computes SHA-256 digests for content payloads and parsing configurations,
    maintains a fast in-memory index backed by disk JSON/binary files, and handles
    cache hit retrieval and automatic stale entry invalidation.
    """

    def __init__(self, cache_dir: Path | str | None = None) -> None:
        """Initialize the payload cache with an optional disk cache directory."""
        if cache_dir is not None:
            self.cache_dir = Path(cache_dir)
        else:
            self.cache_dir = Path(".cache/payload_cache")

        self.cache_dir.mkdir(parents=True, exist_ok=True)

        # In-memory digest index: digest -> payload result
        self._index: dict[str, Any] = {}
        # Document ID mapping: doc_id -> digest
        self._doc_map: dict[str, str] = {}
        # Document config mapping: doc_id -> config dict
        self._doc_config: dict[str, dict[str, Any]] = {}
        # Lock guarding in-memory index and disk store operations
        self._lock = threading.RLock()

    def compute_digest(self, content: str | bytes, config: dict[str, Any] | None = None) -> str:
        """Compute SHA-256 digest from content payload and configuration dictionary."""
        content_bytes = content.encode("utf-8") if isinstance(content, str) else content
        hasher = hashlib.sha256()
        hasher.update(f"{len(content_bytes)}:".encode("ascii"))
        hasher.update(content_bytes)

        if config:
            config_json = json.dumps(config, sort_keys=True)
            hasher.update(b":config:" + config_json.encode("utf-8"))

        return hasher.hexdigest()

    def get(self, content: str | bytes, config: dict[str, Any] | None = None) -> CacheLookupResult:
        """Lookup a cached payload by content and configuration without re-parsing."""
        digest = self.compute_digest(content, config)

        with self._lock:
            if digest in self._index:
                return CacheLookupResult(
                    hit=True,
                    cached_result=self._index[digest],
                    digest=digest,
                    reparsed=False,
                    invalidated=False,
                )

            # Check disk store
            cached_disk = self._load_from_disk(digest)
            if cached_disk is not None:
                self._index[digest] = cached_disk
                return CacheLookupResult(
                    hit=True,
                    cached_result=cached_disk,
                    digest=digest,
                    reparsed=False,
                    invalidated=False,
                )

        return CacheLookupResult(
            hit=False,
            cached_result=None,
            digest=digest,
            reparsed=False,
            invalidated=False,
        )

    def set(
        self,
        content: str | bytes,
        result: Any,  # noqa: ANN401
        config: dict[str, Any] | None = None,
        doc_id: str | None = None,
    ) -> str:
        """Store a parsed result in the in-memory index and disk store."""
        digest = self.compute_digest(content, config)
        with self._lock:
            self._save_to_disk(digest, result)

            if doc_id:
                old_digest = self._doc_map.get(doc_id)
                self._doc_map[doc_id] = digest
                if old_digest and old_digest != digest and old_digest not in self._doc_map.values():
                    self.invalidate_digest(old_digest)
                if config is not None:
                    self._doc_config[doc_id] = config

            self._index[digest] = result
        return digest

    def invalidate_digest(self, digest: str) -> bool:
        """Invalidate a cache entry by digest, clearing in-memory index and disk store."""
        if not _is_valid_digest(digest):
            return False
        removed = False
        with self._lock:
            if digest in self._index:
                del self._index[digest]
                removed = True

            json_file = self.cache_dir / f"{digest}.json"
            if json_file.exists():
                try:
                    json_file.unlink()
                    removed = True
                except OSError as err:
                    logger.warning("Failed to delete disk cache file %s: %s", json_file, err)

            bin_file = self.cache_dir / f"{digest}.bin"
            if bin_file.exists():
                try:
                    bin_file.unlink()
                    removed = True
                except OSError as err:
                    logger.warning("Failed to delete disk cache file %s: %s", bin_file, err)

        return removed

    def invalidate_doc(self, doc_id: str) -> bool:
        """Invalidate cache entry associated with a document ID."""
        with self._lock:
            old_digest = self._doc_map.pop(doc_id, None)
            self._doc_config.pop(doc_id, None)
            if old_digest and old_digest not in self._doc_map.values():
                return self.invalidate_digest(old_digest)
        return False

    def invalidate(
        self, content_or_digest: str | bytes, config: dict[str, Any] | None = None
    ) -> bool:
        """Invalidate cache entry for content payload or digest."""
        if isinstance(content_or_digest, str) and _is_valid_digest(content_or_digest):
            return self.invalidate_digest(content_or_digest)
        digest = self.compute_digest(content_or_digest, config)
        return self.invalidate_digest(digest)

    def process(
        self,
        content: str | bytes,
        parse_fn: Callable[[], Any],
        config: dict[str, Any] | None = None,
        doc_id: str | None = None,
    ) -> CacheLookupResult:
        """Process content through pipeline, returning cached result or parsing anew."""
        digest = self.compute_digest(content, config)
        was_invalidated = False

        with self._lock:
            if doc_id:
                old_digest = self._doc_map.get(doc_id)
                if old_digest and old_digest != digest:
                    self._doc_map.pop(doc_id, None)
                    self._doc_config.pop(doc_id, None)
                    if old_digest not in self._doc_map.values():
                        self.invalidate_digest(old_digest)
                    was_invalidated = True

            lookup = self.get(content, config)
            if lookup.hit and not was_invalidated:
                if doc_id:
                    self._doc_map[doc_id] = digest
                    if config is not None:
                        self._doc_config[doc_id] = config
                return lookup

        # Miss or invalidated: re-parse fresh content outside lock
        fresh_result = parse_fn()
        self.set(content, fresh_result, config=config, doc_id=doc_id)

        return CacheLookupResult(
            hit=False,
            cached_result=fresh_result,
            digest=digest,
            reparsed=True,
            invalidated=was_invalidated,
        )

    def clear(self) -> None:
        """Clear all in-memory entries, disk cache entries, and orphaned temp files."""
        with self._lock:
            for digest in list(self._index.keys()):
                self.invalidate_digest(digest)
            if self.cache_dir.is_dir():
                for pattern in ("*.json", "*.bin", "*.tmp.*"):
                    for entry in self.cache_dir.glob(pattern):
                        if entry.is_file():
                            with suppress(OSError):
                                entry.unlink()
            self._index.clear()
            self._doc_map.clear()
            self._doc_config.clear()

    @staticmethod
    def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
        """Atomically write bytes to target_path via temp file, fsync, and os.replace."""
        temp_path = target_path.parent / f"{target_path.name}.tmp.{uuid4().hex}"
        try:
            with temp_path.open("wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            atomic_replace_with_retry(temp_path, target_path)
        finally:
            if temp_path.exists():
                with suppress(OSError):
                    temp_path.unlink()

    def _save_to_disk(self, digest: str, result: Any) -> None:  # noqa: ANN401
        """Save payload result to disk atomically as JSON or binary."""
        if not _is_valid_digest(digest):
            return
        if isinstance(result, bytes):
            bin_path = self.cache_dir / f"{digest}.bin"
            self._atomic_write_bytes(bin_path, result)
            json_path = self.cache_dir / f"{digest}.json"
            if json_path.exists():
                with suppress(OSError):
                    json_path.unlink()
        else:
            json_path = self.cache_dir / f"{digest}.json"
            envelope = {"digest": digest, "payload": result}
            try:
                content_str = json.dumps(envelope, indent=2)
            except (TypeError, ValueError) as err:
                logger.warning("Could not serialize cache payload for digest %s: %s", digest, err)
                return
            self._atomic_write_bytes(json_path, content_str.encode("utf-8"))
            bin_path = self.cache_dir / f"{digest}.bin"
            if bin_path.exists():
                with suppress(OSError):
                    bin_path.unlink()

    def _load_from_disk(self, digest: str) -> Any | None:  # noqa: ANN401
        """Load payload result from disk if present."""
        if not _is_valid_digest(digest):
            return None
        bin_path = self.cache_dir / f"{digest}.bin"
        if bin_path.exists():
            try:
                return bin_path.read_bytes()
            except OSError as err:
                logger.warning("Could not read binary cache file %s: %s", bin_path, err)

        json_path = self.cache_dir / f"{digest}.json"
        if json_path.exists():
            try:
                text = json_path.read_text(encoding="utf-8")
                envelope = json.loads(text)
            except (json.JSONDecodeError, UnicodeDecodeError) as err:
                logger.warning("Evicting corrupt JSON cache file %s: %s", json_path, err)
                with suppress(OSError):
                    json_path.unlink()
            except OSError as err:
                logger.warning("Could not read JSON cache file %s: %s", json_path, err)
            else:
                if isinstance(envelope, dict) and "payload" in envelope:
                    stored_digest = envelope.get("digest")
                    if "digest" in envelope and stored_digest != digest:
                        logger.warning(
                            "Evicting digest-mismatched JSON cache file %s (expected %s, got %s)",
                            json_path,
                            digest,
                            stored_digest,
                        )
                        with suppress(OSError):
                            json_path.unlink()
                        return None
                    return envelope["payload"]
                return envelope

        return None
