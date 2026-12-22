"""BDD step definitions for the External Golden Corpus manifest, fetcher, and parser invariants."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import (
    DocumentCorruptedError,
    LegacyDocumentFormatError,
    ParserError,
    UnsupportedFormatError,
)
from notebookbridge.extractors.parsers import CompositeDocumentParser

if TYPE_CHECKING:
    from types import ModuleType

FEATURE = "../../features/sources_discovery/external_golden_corpus.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = REPO_ROOT / "tests" / "fixtures" / "external_corpus" / "manifest.json"
FETCHER_PATH = REPO_ROOT / "scripts" / "fetch_external_corpus.py"
DEFAULT_CACHE_DIR = REPO_ROOT / ".cache" / "external_corpus"

_MAX_FILE_BYTES_LIMIT = 10 * 1024 * 1024
_MAX_TOTAL_BYTES_LIMIT = 150 * 1024 * 1024
_MIN_NO_TRUNCATION_CHARS = 280
_VALID_CATEGORIES = frozenset({"nominal", "edge", "exceptional"})
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

_SUPPORTED_PARSED_EXTS = frozenset(
    {".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".txt", ".md", ".json"}
)
_LEGACY_OR_EXCEPTIONAL_EXTS = frozenset(
    {".doc", ".ppt", ".xls", ".rtf", ".odt", ".mp3", ".wav", ".m4a", ".noext", ".xml"}
)


def _load_fetcher_module() -> ModuleType:
    """Load scripts/fetch_external_corpus.py cleanly via importlib."""
    if not FETCHER_PATH.is_file():
        msg = f"Fetcher script not found: {FETCHER_PATH}"
        raise FileNotFoundError(msg)
    spec = importlib.util.spec_from_file_location("fetch_external_corpus", FETCHER_PATH)
    if spec is None or spec.loader is None:
        msg = f"Unable to create module spec for {FETCHER_PATH}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["fetch_external_corpus"] = module
    spec.loader.exec_module(module)
    return module


def _is_safe_relative_filename(filename: str) -> bool:
    """Return True when filename is a safe relative path without traversal."""
    if not filename or filename.startswith(("/", "\\")):
        return False
    normalized = filename.replace("\\", "/")
    parts = Path(normalized).parts
    if not parts or ".." in parts:
        return False
    return not (len(filename) >= 2 and filename[1] == ":")


def _check_sha256_with_fetcher(fetcher: ModuleType, file_path: Path, expected: str) -> bool:
    """Verify a file's sha256 using the fetcher module's verification helper."""
    for name in ("verify_sha256", "verify_file_checksum", "verify_checksum"):
        fn = getattr(fetcher, name, None)
        if callable(fn):
            return bool(fn(file_path, expected))
    for name in ("compute_sha256", "sha256_file"):
        fn = getattr(fetcher, name, None)
        if callable(fn):
            return str(fn(file_path)).lower() == expected.lower()
    msg = (
        "scripts/fetch_external_corpus.py must expose a checksum helper "
        "(verify_sha256/verify_file_checksum/verify_checksum/compute_sha256/sha256_file)"
    )
    raise AssertionError(msg)


def _resolve_cache_dir() -> Path:
    override = os.environ.get("NOTEBOOKBRIDGE_EXTERNAL_CORPUS_DIR", "").strip()
    if override:
        return Path(override)
    return DEFAULT_CACHE_DIR


def _manifest_entries(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    raw = manifest.get("entries")
    if isinstance(raw, list):
        return [entry for entry in raw if isinstance(entry, dict)]
    return []


@scenario(
    FEATURE,
    "External Golden Corpus manifest enforces schema, licensing, and safety invariants",
)
def test_manifest_enforces_schema_licensing_and_safety_invariants() -> None:
    """Scenario 1: Manifest schema, licensing, URL safety, and sha256 invariants."""


@scenario(
    FEATURE,
    "Fetcher validates cached file checksums and rejects path traversal",
)
def test_fetcher_validates_checksums_and_rejects_path_traversal() -> None:
    """Scenario 2: Fetcher checksum verification and validate_manifest safety checks."""


@pytest.mark.external_corpus
@scenario(
    FEATURE,
    "Cached External Golden Corpus entries satisfy format invariants without crashing",
)
def test_cached_external_golden_corpus_format_invariants() -> None:
    """Scenario 3: Opt-in parser checks against locally cached real-world corpus files."""


# ---------------------------------------------------------------------------
# Scenario 1: Manifest schema, licensing, and safety invariants
# ---------------------------------------------------------------------------


@given(
    "the External Golden Corpus manifest file at tests/fixtures/external_corpus/manifest.json",
    target_fixture="manifest_ctx",
)
def given_external_corpus_manifest() -> dict[str, Any]:
    assert MANIFEST_PATH.is_file(), f"Missing manifest file: {MANIFEST_PATH}"
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert isinstance(manifest, dict)
    return {"manifest": manifest}


@when("the manifest schema, licensing, and safety invariants are checked")
def when_check_manifest_invariants(manifest_ctx: dict[str, Any]) -> None:
    manifest = manifest_ctx["manifest"]
    entries = _manifest_entries(manifest)
    manifest_ctx["entries"] = entries


@then("schema_version is 1 with zero_large_binaries enabled and size limits enforced")
def then_manifest_header_valid(manifest_ctx: dict[str, Any]) -> None:
    manifest = manifest_ctx["manifest"]
    assert manifest.get("schema_version") == 1
    assert manifest.get("zero_large_binaries") is True

    max_file_bytes = manifest.get("max_file_bytes")
    max_total_bytes = manifest.get("max_total_bytes")
    assert isinstance(max_file_bytes, int)
    assert 0 < max_file_bytes <= _MAX_FILE_BYTES_LIMIT
    assert isinstance(max_total_bytes, int)
    assert 0 < max_total_bytes <= _MAX_TOTAL_BYTES_LIMIT


@then(
    "every entry has a unique id, valid category, license, https URL, "
    "safe relative filename, and valid sha256"
)
def then_manifest_entries_valid(manifest_ctx: dict[str, Any]) -> None:
    entries: list[dict[str, Any]] = manifest_ctx["entries"]
    assert entries, "Manifest must contain at least one entry"

    seen_ids: set[str] = set()
    categories_seen: set[str] = set()

    for entry in entries:
        entry_id = entry.get("id")
        assert isinstance(entry_id, str), f"Invalid entry id: {entry!r}"
        assert entry_id.strip(), f"Empty entry id: {entry!r}"
        assert entry_id not in seen_ids, f"Duplicate entry id: {entry_id}"
        seen_ids.add(entry_id)

        category = entry.get("category")
        assert category in _VALID_CATEGORIES, f"Entry {entry_id} has invalid category: {category!r}"
        categories_seen.add(category)

        license_value = entry.get("license")
        assert isinstance(license_value, str), f"Entry {entry_id} is missing license string"
        assert license_value.strip(), f"Entry {entry_id} is missing non-empty license"

        url = entry.get("url")
        assert isinstance(url, str), f"Entry {entry_id} URL must be a string, got {url!r}"
        assert url.startswith("https://"), f"Entry {entry_id} must use an https:// URL, got {url!r}"

        filename = entry.get("filename")
        assert isinstance(filename, str), f"Entry {entry_id} filename must be a string"
        assert _is_safe_relative_filename(filename), (
            f"Entry {entry_id} has unsafe filename: {filename!r}"
        )

        sha256 = entry.get("sha256")
        if sha256 is not None:
            assert isinstance(sha256, str), (
                f"Entry {entry_id} sha256 must be string or null, got {sha256!r}"
            )
            assert _SHA256_HEX_RE.match(sha256), f"Entry {entry_id} has invalid sha256: {sha256!r}"

    manifest_ctx["categories_seen"] = categories_seen


@then("the manifest contains at least one nominal, edge, and exceptional entry")
def then_manifest_has_all_categories(manifest_ctx: dict[str, Any]) -> None:
    categories_seen: set[str] = manifest_ctx["categories_seen"]
    missing = _VALID_CATEGORIES - categories_seen
    assert not missing, f"Manifest is missing required categories: {sorted(missing)}"


# ---------------------------------------------------------------------------
# Scenario 2: Fetcher checksum verification and validate_manifest safety
# ---------------------------------------------------------------------------


@given(
    "the external corpus fetcher script loaded from scripts/fetch_external_corpus.py",
    target_fixture="fetcher_ctx",
)
def given_fetcher_module(tmp_path: Path) -> dict[str, Any]:
    fetcher = _load_fetcher_module()
    assert hasattr(fetcher, "validate_manifest"), (
        "scripts/fetch_external_corpus.py must define validate_manifest"
    )
    assert callable(fetcher.validate_manifest), "validate_manifest must be callable"
    return {"fetcher": fetcher, "tmp_path": tmp_path}


@when("a cached file is verified with matching and tampered sha256 checksums")
def when_verify_checksums(fetcher_ctx: dict[str, Any]) -> None:
    fetcher: ModuleType = fetcher_ctx["fetcher"]
    tmp_path: Path = fetcher_ctx["tmp_path"]

    payload = b"notebookbridge-external-golden-corpus-checksum-sample"
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    valid_file = tmp_path / "valid.txt"
    valid_file.write_bytes(payload)

    tampered_file = tmp_path / "tampered.txt"
    tampered_file.write_bytes(payload + b"-tampered")

    fetcher_ctx["valid_ok"] = _check_sha256_with_fetcher(fetcher, valid_file, expected_sha256)
    fetcher_ctx["tampered_ok"] = _check_sha256_with_fetcher(fetcher, tampered_file, expected_sha256)


@when("manifest entries with path traversal filenames or non-https URLs are validated")
def when_validate_bad_manifests(fetcher_ctx: dict[str, Any]) -> None:
    fetcher: ModuleType = fetcher_ctx["fetcher"]
    validate_manifest = fetcher.validate_manifest

    base_entry = {
        "id": "bad-entry",
        "category": "exceptional",
        "license": "CC0-1.0",
        "url": "https://example.org/sample.pdf",
        "filename": "sample.pdf",
        "sha256": None,
    }
    traversal_manifest = {
        "schema_version": 1,
        "zero_large_binaries": True,
        "max_file_bytes": _MAX_FILE_BYTES_LIMIT,
        "max_total_bytes": _MAX_TOTAL_BYTES_LIMIT,
        "entries": [{**base_entry, "filename": "../escape.pdf"}],
    }
    http_manifest = {
        "schema_version": 1,
        "zero_large_binaries": True,
        "max_file_bytes": _MAX_FILE_BYTES_LIMIT,
        "max_total_bytes": _MAX_TOTAL_BYTES_LIMIT,
        "entries": [{**base_entry, "url": "http://example.org/sample.pdf"}],
    }

    traversal_errors = validate_manifest(traversal_manifest)
    http_errors = validate_manifest(http_manifest)

    fetcher_ctx["traversal_rejected"] = bool(traversal_errors)
    fetcher_ctx["http_rejected"] = bool(http_errors)


@then("the matching file passes checksum verification and the tampered file fails")
def then_checksum_verification_results(fetcher_ctx: dict[str, Any]) -> None:
    assert fetcher_ctx["valid_ok"] is True
    assert fetcher_ctx["tampered_ok"] is False


@then("validate_manifest rejects traversal filenames and non-https URLs")
def then_validate_manifest_rejects_bad_entries(fetcher_ctx: dict[str, Any]) -> None:
    assert fetcher_ctx["traversal_rejected"] is True, (
        "validate_manifest must reject '../escape.pdf' filename traversal"
    )
    assert fetcher_ctx["http_rejected"] is True, (
        "validate_manifest must reject non-https 'http://' URLs"
    )


# ---------------------------------------------------------------------------
# Scenario 3: Opt-in cached corpus parser format invariants
# ---------------------------------------------------------------------------


@given(
    "the External Golden Corpus cache directory and manifest entries",
    target_fixture="corpus_ctx",
)
def given_cached_external_corpus() -> dict[str, Any]:
    assert MANIFEST_PATH.is_file(), f"Missing manifest file: {MANIFEST_PATH}"
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entries = _manifest_entries(manifest)
    cache_dir = _resolve_cache_dir()

    present_entries: list[tuple[dict[str, Any], Path]] = []
    for entry in entries:
        filename = str(entry.get("filename", ""))
        if not _is_safe_relative_filename(filename):
            continue
        candidate = cache_dir / filename
        if candidate.is_file():
            present_entries.append((entry, candidate))

    if not present_entries:
        require_env = os.environ.get("NOTEBOOKBRIDGE_REQUIRE_EXTERNAL_CORPUS", "").strip()
        if require_env == "1":
            pytest.fail(
                f"External Golden Corpus cache at {cache_dir} is empty "
                "and NOTEBOOKBRIDGE_REQUIRE_EXTERNAL_CORPUS=1 is set"
            )
        pytest.skip("External Golden Corpus cache is empty; run scripts/fetch_external_corpus.py")

    return {"present_entries": present_entries}


def _check_supported_entry(
    parser: CompositeDocumentParser,
    entry: dict[str, Any],
    path: Path,
    entry_id: str,
) -> list[str]:
    """Validate a cached entry with a supported parsed extension."""
    raw_expectations = entry.get("expectations")
    expectations: dict[str, Any] = raw_expectations if isinstance(raw_expectations, dict) else {}
    allow_parse_error = bool(expectations.get("allow_parse_error", False))
    expect_unsupported_or_quarantine = bool(
        expectations.get("expect_unsupported_or_quarantine", False)
    )
    expect_low_yield_warning = bool(expectations.get("expect_low_yield_warning", False))
    expect_no_280_truncation = bool(expectations.get("expect_no_280_truncation", False))
    min_chars = expectations.get("min_chars")

    try:
        doc = parser.parse(path)
    except (
        DocumentCorruptedError,
        LegacyDocumentFormatError,
        UnsupportedFormatError,
        ParserError,
    ) as exc:
        if not allow_parse_error and not expect_unsupported_or_quarantine:
            return [f"{entry_id}: unexpected parse error {type(exc).__name__}: {exc}"]
        return []
    except Exception as exc:  # noqa: BLE001
        if not allow_parse_error:
            return [f"{entry_id}: unhandled exception {type(exc).__name__}: {exc}"]
        return []

    failures: list[str] = []
    content = doc.content or ""
    if (
        not allow_parse_error
        and not expect_unsupported_or_quarantine
        and isinstance(min_chars, int)
        and content
        and len(content) < min_chars
    ):
        failures.append(f"{entry_id}: extracted length {len(content)} < min_chars {min_chars}")

    if expect_low_yield_warning and not getattr(doc.metadata, "low_yield_warning", False):
        failures.append(f"{entry_id}: expected low_yield_warning metadata to be truthy")

    if expect_no_280_truncation and len(content) <= _MIN_NO_TRUNCATION_CHARS:
        failures.append(
            f"{entry_id}: expected len(doc.content) > {_MIN_NO_TRUNCATION_CHARS}, "
            f"got {len(content)}"
        )
    return failures


def _check_legacy_or_exceptional_entry(
    parser: CompositeDocumentParser,
    entry: dict[str, Any],
    path: Path,
    entry_id: str,
) -> list[str]:
    """Validate graceful handling for legacy or exceptional extensions."""
    raw_expectations = entry.get("expectations")
    expectations: dict[str, Any] = raw_expectations if isinstance(raw_expectations, dict) else {}
    allow_parse_error = bool(expectations.get("allow_parse_error", False))
    try:
        parser.parse(path)
    except (
        UnsupportedFormatError,
        LegacyDocumentFormatError,
        DocumentCorruptedError,
        ParserError,
    ):
        return []
    except Exception as exc:  # noqa: BLE001
        if not allow_parse_error:
            return [
                (
                    f"{entry_id}: unhandled exception for legacy/exceptional format "
                    f"{type(exc).__name__}: {exc}"
                )
            ]
    return []


@when(
    "each cached corpus entry is parsed with CompositeDocumentParser "
    "or checked for graceful handling"
)
def when_parse_cached_entries(corpus_ctx: dict[str, Any]) -> None:
    parser = CompositeDocumentParser()
    failures: list[str] = []

    for entry, path in corpus_ctx["present_entries"]:
        entry_id = str(entry.get("id", path.name))
        suffix = path.suffix.lower()
        if suffix in _SUPPORTED_PARSED_EXTS:
            failures.extend(_check_supported_entry(parser, entry, path, entry_id))
        elif suffix in _LEGACY_OR_EXCEPTIONAL_EXTS or not suffix:
            failures.extend(_check_legacy_or_exceptional_entry(parser, entry, path, entry_id))
        else:
            failures.append(f"{entry_id}: unclassified file extension {suffix!r}")

    corpus_ctx["failures"] = failures


@then(
    "every cached entry satisfies its declared parse error, min_chars, warning, "
    "and truncation invariants"
)
def then_cached_entries_valid(corpus_ctx: dict[str, Any]) -> None:
    failures: list[str] = corpus_ctx["failures"]
    assert not failures, "External Golden Corpus invariant failures:\n" + "\n".join(failures)
