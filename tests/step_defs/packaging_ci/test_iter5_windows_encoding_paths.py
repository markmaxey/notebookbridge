"""BDD step definitions for Iteration 5 WS-3 Windows & encoding edge cases."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.services.checkpoint import CheckpointService
from notebookbridge.services.consolidation import (
    ConsolidationMode,
    ConsolidationService,
    LosslessBundleCodec,
)
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.utils.cloud_placeholders import scan_local_folder
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii
from notebookbridge.utils.metadata import extract_file_metadata
from notebookbridge.utils.packaging import generate_pyinstaller_spec

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/packaging_ci/iter5_windows_encoding_paths.feature"


class _StrictCp1252Stream(io.TextIOWrapper):
    """Text stream that raises UnicodeEncodeError on non-cp1252 characters."""

    def __init__(self) -> None:
        super().__init__(io.BytesIO(), encoding="cp1252", errors="strict")


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "JsonStateRepository loads UTF-8 BOM state file without error")
def test_json_state_loads_utf8_bom() -> None:
    pass


@scenario(FEATURE_FILE, "AtomicJsonStateRepository loads UTF-8 BOM state file without error")
def test_atomic_json_state_loads_utf8_bom() -> None:
    pass


@scenario(FEATURE_FILE, "SessionRecoveryEngine loads UTF-8 BOM checkpoint without purging it")
def test_session_recovery_loads_utf8_bom() -> None:
    pass


@scenario(FEATURE_FILE, "DiagnosticExporter strips UTF-8 BOM when reading log file")
def test_diagnostics_strips_utf8_bom() -> None:
    pass


@scenario(FEATURE_FILE, "JsonStateRepository normalizes Windows backslash keys on load and save")
def test_json_state_normalizes_windows_keys() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AtomicJsonStateRepository handles Unicode, emoji, and space keys in round-trip",
)
def test_atomic_json_state_unicode_keys() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "ConsolidationService uncompact handles CRLF bundle framing without error",
)
def test_consolidation_uncompact_crlf_framing() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "ConsolidationService lossless split preserves CRLF and mixed line endings verbatim",
)
def test_consolidation_split_preserves_mixed_eol() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "ConsolidationService handles Unicode, CJK, accented, emoji, and space titles",
)
def test_consolidation_unicode_titles() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Cloud placeholder scanner handles Unicode, CJK, emoji, and spaces in paths",
)
def test_cloud_placeholder_unicode_paths() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Metadata extraction parses Windows drive-letter and UNC path strings accurately",
)
def test_metadata_windows_and_unc_paths() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Metadata extraction handles Unicode, accented, emoji, and space filenames",
)
def test_metadata_unicode_filenames() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Owned modules emit no UnicodeEncodeError under strict cp1252 stdout and stderr",
)
def test_strict_cp1252_stdio() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Diagnostics sanitize_pii scrubs Windows backslash and forward-slash user paths",
)
def test_diagnostics_windows_slashes() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Diagnostics sanitize_pii scrubs Windows user paths matching getpass username",
)
def test_diagnostics_windows_path_with_getpass_user() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Diagnostics sanitize_pii scrubs Windows user paths with Unicode accented usernames",
)
def test_diagnostics_windows_unicode_username() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Packaging spec generation handles Unicode directory names with spaces",
)
def test_packaging_unicode_dir() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CheckpointService skips already-synced Windows backslash vs forward-slash paths",
)
def test_checkpoint_skips_windows_path_variants() -> None:
    pass


# --- Given steps ---


@given("a JsonStateRepository state file encoded with UTF-8 BOM and CRLF line endings")
def given_json_state_bom(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state_bom.json"
    content_hash = ContentHash.from_payload("hello bom").hash_value
    payload = {
        "entries": {
            "doc-bom": {
                "source_id": "doc-bom",
                "content_hash": content_hash,
                "notebooklm_id": "nb-1",
                "last_synced_at": "2026-12-21T00:00:00+00:00",
            }
        }
    }
    raw = json.dumps(payload, indent=2).replace("\n", "\r\n")
    state_file.write_bytes(b"\xef\xbb\xbf" + raw.encode("utf-8"))
    ctx["state_file"] = state_file
    ctx["content_hash"] = content_hash


@given("an AtomicJsonStateRepository state file encoded with UTF-8 BOM and mixed line endings")
def given_atomic_state_bom(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "atomic_state_bom.json"
    content_hash = ContentHash.from_payload("hello atomic bom").hash_value
    payload = {
        "entries": {
            "doc-bom": {
                "source_id": "doc-bom",
                "content_hash": content_hash,
                "notebooklm_id": "nb-2",
                "last_synced_at": "2026-12-21T00:00:00+00:00",
            }
        }
    }
    lines = json.dumps(payload, indent=2).split("\n")
    mixed = "".join(line + ("\r\n" if idx % 2 == 0 else "\n") for idx, line in enumerate(lines))
    state_file.write_bytes(b"\xef\xbb\xbf" + mixed.encode("utf-8"))
    ctx["state_file"] = state_file
    ctx["content_hash"] = content_hash


@given("a SessionRecoveryEngine checkpoint file encoded with UTF-8 BOM and CRLF line endings")
def given_session_checkpoint_bom(ctx: dict[str, Any], tmp_path: Path) -> None:
    ckpt_file = tmp_path / "session_checkpoint.json"
    payload = {
        "session_id": "sess-bom-1",
        "config_hash": "abc123",
        "started_at": 1700000000.0,
        "current_step": "parsed",
        "completed_source_ids": ["src-1"],
        "in_flight_source_id": None,
        "ttl_timestamp": 1900000000.0,
    }
    raw = json.dumps(payload, indent=2).replace("\n", "\r\n")
    ckpt_file.write_bytes(b"\xef\xbb\xbf" + raw.encode("utf-8"))
    ctx["ckpt_file"] = ckpt_file


@given("a diagnostic log file encoded with UTF-8 BOM and CRLF line endings")
def given_diagnostic_log_bom(ctx: dict[str, Any], tmp_path: Path) -> None:
    log_file = tmp_path / "errors_bom.log"
    raw = "2026-12-21 ERROR First line\r\n2026-12-21 INFO Second line\r\n"
    log_file.write_bytes(b"\xef\xbb\xbf" + raw.encode("utf-8"))
    ctx["log_file"] = log_file
    ctx["zip_path"] = tmp_path / "diag_bom.zip"


@given("a JsonStateRepository state file with a Windows backslash source ID key")
def given_json_state_windows_key(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "win_keys.json"
    content_hash = ContentHash.from_payload("win content").hash_value
    win_key = r"C:\Users\alice\notes.md"
    payload = {
        "entries": {
            win_key: {
                "source_id": win_key,
                "content_hash": content_hash,
                "notebooklm_id": "nb-win-1",
                "last_synced_at": "2026-12-21T00:00:00+00:00",
            }
        }
    }
    state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    ctx["state_file"] = state_file
    ctx["content_hash"] = content_hash
    ctx["fwd_key"] = "C:/Users/alice/notes.md"


@given("an AtomicJsonStateRepository with Unicode, CJK, emoji, and space path keys")
def given_atomic_unicode_keys(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["state_file"] = tmp_path / "unicode state 日本語.json"
    ctx["keys"] = [
        "notes/café résumé.md",
        "docs/日本語ファイル.txt",
        "emoji/rocket_\U0001f680_launch.md",
        r"C:\Users\alice\My Notes\αβγ.md",
    ]
    state = IngestionState()
    for idx, key in enumerate(ctx["keys"]):
        state.register_source(
            source_id=key,
            content_hash=ContentHash.from_payload(f"body-{idx}"),
            notebooklm_id=f"nb-{idx}",
        )
    ctx["state"] = state


@given("a lossless bundle whose framing newlines were converted to CRLF")
def given_crlf_framed_bundle(ctx: dict[str, Any]) -> None:
    original = SourceDocument(
        id="doc-crlf-1",
        title="CRLF Framing Test",
        content="Alpha line\nBeta line\nGamma line",
        metadata=ContextMetadata(title="CRLF Framing Test", file_format=".md"),
    )
    packed = LosslessBundleCodec.pack_document(original)
    # Convert only framing newlines to CRLF (keep body identical to its SHA)
    body = original.content
    head, tail = packed.split(f"\n\n{body}\n", 1)
    crlf_bundle = head.replace("\n", "\r\n") + f"\r\n\r\n{body}\r\n" + tail.replace("\n", "\r\n")
    ctx["original"] = original
    ctx["bundle_text"] = crlf_bundle


@given("a document containing CRLF, LF, and mixed line endings exceeding the word cap")
def given_mixed_eol_document(ctx: dict[str, Any]) -> None:
    body = (
        "one two three four\r\n"
        "five six seven eight\n"
        "nine ten eleven twelve\r\n\r\n"
        "thirteen fourteen fifteen sixteen\n\n"
        "seventeen eighteen nineteen twenty"
    )
    doc = SourceDocument(
        id="doc-mixed-eol",
        title="Mixed EOL",
        content=body,
        metadata=ContextMetadata(title="Mixed EOL", file_format=".txt"),
    )
    ctx["original"] = doc


@given("documents with Unicode, CJK, accented, emoji, and space titles and bodies")
def given_unicode_documents(ctx: dict[str, Any]) -> None:
    docs = [
        SourceDocument(
            id="doc/café résumé.md",
            title="Café & Résumé — 日本語 \U0001f4da",
            content="Contenido en español. 日本語のテスト。\U0001f680",
            metadata=ContextMetadata(
                title="Café & Résumé — 日本語 \U0001f4da",
                resource_location=r"\\server\share\日本語\café doc.md",
                file_format=".md",
            ),
        ),
        SourceDocument(
            id="emoji/\U0001f525.txt",
            title="\U0001f525\U0001f680",
            content="Emoji-only title test body with spaces.",
            metadata=ContextMetadata(title="\U0001f525\U0001f680", file_format=".txt"),
        ),
    ]
    ctx["docs"] = docs


@given("a folder containing Unicode, CJK, accented, emoji, and space filenames and a placeholder")
def given_unicode_folder(ctx: dict[str, Any], tmp_path: Path) -> None:
    folder = tmp_path / "folder 日本語 \U0001f4c1"
    folder.mkdir(parents=True)
    files = [
        folder / "café résumé.md",
        folder / "日本語ノート.txt",
        folder / "rocket \U0001f680.md",
    ]
    for f in files:
        f.write_text("hello unicode", encoding="utf-8")
    placeholder = folder / "cloud doc.md.onedrive_placeholder"
    placeholder.write_bytes(b"")
    ctx["folder"] = folder
    ctx["expected_files"] = files
    ctx["placeholder"] = placeholder


@given("Windows drive-letter, forward-slash drive, and UNC path strings")
def given_windows_and_unc_paths(ctx: dict[str, Any]) -> None:
    ctx["path_cases"] = [
        (r"C:\Users\alice\file.txt", "file.txt", "C:/Users/alice/file.txt", ".txt"),
        ("D:/data/note.md", "note.md", "D:/data/note.md", ".md"),
        (
            r"\\server\share\folder\doc.md",
            "doc.md",
            "//server/share/folder/doc.md",
            ".md",
        ),
    ]


@given("a local file with Unicode, CJK, accented, emoji, and spaces in its path")
def given_unicode_local_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    target_dir = tmp_path / "café 日本語 \U0001f4c2"
    target_dir.mkdir(parents=True)
    target = target_dir / "résumé ノート \U0001f680.md"
    target.write_text("Sample unicode content", encoding="utf-8")
    ctx["target"] = target


@given("stdout and stderr are mocked with strict cp1252 encoding")
def given_strict_cp1252_streams(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["tmp_path"] = tmp_path
    ctx["out"] = _StrictCp1252Stream()
    ctx["err"] = _StrictCp1252Stream()


@given("raw diagnostics text containing backslash and forward-slash Windows user paths")
def given_windows_slash_paths_diag(ctx: dict[str, Any]) -> None:
    ctx["raw"] = (
        r"Read error at C:\Users\JaneDoe\Documents\secret.txt "
        "and fallback C:/Users/JohnSmith/Desktop/notes.md"
    )


@given("raw diagnostics text containing a forward-slash Windows path with the current username")
def given_windows_path_getpass_user(ctx: dict[str, Any]) -> None:
    ctx["raw"] = "Failed opening C:/Users/AliceWonder/private/key.pem"
    ctx["mock_user"] = "AliceWonder"


@given("raw diagnostics text containing a Windows path with an accented username")
def given_windows_unicode_username(ctx: dict[str, Any]) -> None:
    ctx["raw"] = r"Failed opening C:\Users\JoséMüller\Documents\notes.md"


@given("a target spec path inside a Unicode directory containing spaces")
def given_unicode_spec_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["spec_path"] = tmp_path / "build 日本語 café \U0001f4e6" / "notebookbridge.spec"


@given("a JsonStateRepository state file containing a Windows backslash source ID")
def given_checkpoint_windows_state(ctx: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "ckpt_win_state.json"
    doc_content = "same document body"
    c_hash = ContentHash.from_payload(doc_content)
    win_id = r"C:\Users\alice\report.md"
    payload = {
        "entries": {
            win_id: {
                "source_id": win_id,
                "content_hash": c_hash.hash_value,
                "notebooklm_id": "nb-existing",
                "last_synced_at": "2026-12-21T00:00:00+00:00",
            }
        }
    }
    state_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    ctx["state_file"] = state_file
    ctx["doc"] = SourceDocument(
        id="C:/Users/alice/report.md",
        title="Report",
        content=doc_content,
        content_hash=c_hash,
    )


# --- When steps ---


@when("loading the state with JsonStateRepository")
def when_load_json_state(ctx: dict[str, Any]) -> None:
    repo = JsonStateRepository(ctx["state_file"])
    ctx["loaded_state"] = repo.load()


@when("loading the state with AtomicJsonStateRepository")
def when_load_atomic_state(ctx: dict[str, Any]) -> None:
    repo = AtomicJsonStateRepository(ctx["state_file"])
    ctx["loaded_state"] = repo.load()


@when("loading the checkpoint with SessionRecoveryEngine")
def when_load_session_checkpoint(ctx: dict[str, Any]) -> None:
    engine = SessionRecoveryEngine(ctx["ckpt_file"])
    ctx["checkpoint"] = engine.load_checkpoint()


@when("exporting a diagnostic bundle from the log file")
def when_export_diag_bundle(ctx: dict[str, Any]) -> None:
    exporter = DiagnosticExporter()
    exporter.export_bundle(ctx["zip_path"], ctx["log_file"])


@when("saving and reloading the state with AtomicJsonStateRepository")
def when_save_reload_atomic(ctx: dict[str, Any]) -> None:
    repo = AtomicJsonStateRepository(ctx["state_file"])
    repo.save(ctx["state"])
    ctx["reloaded"] = repo.load()


@when("uncompacting the CRLF-framed bundle")
def when_uncompact_crlf(ctx: dict[str, Any]) -> None:
    service = ConsolidationService()
    ctx["restored"] = service.uncompact(ctx["bundle_text"])


@when("consolidating losslessly and uncompacting the resulting bundles")
def when_consolidate_and_uncompact_mixed(ctx: dict[str, Any]) -> None:
    service = ConsolidationService()
    bundles = service.consolidate(
        [ctx["original"]],
        notebook_name="Mixed EOL Test",
        max_words=6,
        lossless=True,
    )
    ctx["restored"] = service.uncompact(bundles)


@when("consolidating losslessly and uncompacting the bundles")
def when_consolidate_and_uncompact_unicode(ctx: dict[str, Any]) -> None:
    service = ConsolidationService()
    bundles = service.consolidate(
        ctx["docs"],
        notebook_name="日本語 Notebook \U0001f680",
        max_words=500,
        mode=ConsolidationMode.FULL_SYNC,
        lossless=True,
    )
    ctx["bundles"] = bundles
    ctx["restored"] = service.uncompact(bundles)


@when("scanning the folder with scan_local_folder")
def when_scan_unicode_folder(ctx: dict[str, Any]) -> None:
    ctx["scan_result"] = scan_local_folder(ctx["folder"], recursive=True)


@when("extracting metadata for each path string")
def when_extract_windows_metadata(ctx: dict[str, Any]) -> None:
    ctx["meta_results"] = [extract_file_metadata(p) for p, _, _, _ in ctx["path_cases"]]


@when("extracting metadata for the local file")
def when_extract_unicode_metadata(ctx: dict[str, Any]) -> None:
    ctx["meta"] = extract_file_metadata(ctx["target"])


@when(
    "exercising packaging, diagnostics, metadata, json state, checkpoint, "
    "and consolidation with Unicode data"
)
def when_exercise_under_cp1252(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    out: _StrictCp1252Stream = ctx["out"]
    err: _StrictCp1252Stream = ctx["err"]
    error: Exception | None = None
    try:
        with redirect_stdout(out), redirect_stderr(err):
            generate_pyinstaller_spec(str(tmp_path / "cp1252.spec"))
            sanitize_pii(r"C:\Users\José\日本語.txt \U0001f680")
            f = tmp_path / "café \U0001f680.md"
            f.write_text("unicode", encoding="utf-8")
            extract_file_metadata(f)
            repo = JsonStateRepository(tmp_path / "cp1252_state.json")
            svc = CheckpointService(repo)
            doc = SourceDocument(
                id="doc-cp1252",
                title="日本語 \U0001f680",
                content="body with emoji \U0001f680",
            )
            svc.process_batch([doc], lambda _d: "nb-cp1252")
            ConsolidationService().consolidate([doc], notebook_name="café \U0001f680")
            sys.stdout.flush()
            sys.stderr.flush()
    except UnicodeEncodeError as exc:
        error = exc
    ctx["encode_error"] = error


@when("sanitizing the diagnostics text")
def when_sanitize_diag(ctx: dict[str, Any]) -> None:
    mock_user = ctx.get("mock_user")
    if mock_user:
        with patch("notebookbridge.utils.diagnostics.getpass.getuser", return_value=mock_user):
            ctx["sanitized"] = sanitize_pii(ctx["raw"])
    else:
        ctx["sanitized"] = sanitize_pii(ctx["raw"])


@when("generating the PyInstaller spec file")
def when_generate_spec(ctx: dict[str, Any]) -> None:
    ctx["spec_content"] = generate_pyinstaller_spec(str(ctx["spec_path"]))


@when("CheckpointService processes the same document with a forward-slash source ID")
def when_checkpoint_processes_fwd(ctx: dict[str, Any]) -> None:
    repo = JsonStateRepository(ctx["state_file"])
    svc = CheckpointService(repo)
    called: list[str] = []
    stats = svc.process_batch([ctx["doc"]], lambda d: (called.append(d.id), "nb-new")[1])
    ctx["stats"] = stats
    ctx["called"] = called


# --- Then steps ---


@then("the loaded state should contain the expected BOM entry")
def then_state_has_bom_entry(ctx: dict[str, Any]) -> None:
    state: IngestionState = ctx["loaded_state"]
    assert state.is_synced("doc-bom", ctx["content_hash"])


@then("the checkpoint should be loaded intact and remain on disk")
def then_checkpoint_intact(ctx: dict[str, Any]) -> None:
    ckpt = ctx["checkpoint"]
    assert ckpt is not None
    assert ckpt.session_id == "sess-bom-1"
    assert ctx["ckpt_file"].exists()


@then("errors.log inside the bundle should not start with a UTF-8 BOM")
def then_diag_log_no_bom(ctx: dict[str, Any]) -> None:
    with zipfile.ZipFile(ctx["zip_path"], "r") as zf:
        raw_bytes = zf.read("errors.log")
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes.decode("utf-8")
    assert not text.startswith("\ufeff")
    assert "First line" in text


@then("checking is_synced with the forward-slash equivalent should return True")
def then_json_state_win_key_synced(ctx: dict[str, Any]) -> None:
    state: IngestionState = ctx["loaded_state"]
    assert state.is_synced(ctx["fwd_key"], ctx["content_hash"])


@then("all Unicode state entries should round-trip identically")
def then_unicode_entries_round_trip(ctx: dict[str, Any]) -> None:
    reloaded: IngestionState = ctx["reloaded"]
    for idx, key in enumerate(ctx["keys"]):
        assert reloaded.is_synced(key, ContentHash.from_payload(f"body-{idx}"))


@then("the original document content should be restored verbatim")
def then_crlf_restored_verbatim(ctx: dict[str, Any]) -> None:
    restored = ctx["restored"]
    assert len(restored) == 1
    assert restored[0].content == ctx["original"].content


@then("the restored document content should match the original byte-for-byte")
def then_mixed_eol_exact(ctx: dict[str, Any]) -> None:
    restored = ctx["restored"]
    assert len(restored) == 1
    assert restored[0].content == ctx["original"].content


@then("all Unicode titles, ids, and bodies should round-trip cleanly")
def then_unicode_docs_round_trip(ctx: dict[str, Any]) -> None:
    restored = ctx["restored"]
    assert len(restored) == len(ctx["docs"])
    by_id = {d.id: d for d in restored}
    for orig in ctx["docs"]:
        assert orig.id in by_id
        assert by_id[orig.id].title == orig.title
        assert by_id[orig.id].content == orig.content


@then("regular Unicode files should be candidates and the placeholder should be skipped")
def then_unicode_scan_ok(ctx: dict[str, Any]) -> None:
    result = ctx["scan_result"]
    candidate_names = {c["name"] for c in result.candidates}
    expected_names = {f.name for f in ctx["expected_files"]}
    assert candidate_names == expected_names
    skipped_names = {p.name for p in result.skipped_placeholders}
    assert ctx["placeholder"].name in skipped_names


@then("each metadata object should have the expected basename, posix path, and suffix")
def then_windows_metadata_ok(ctx: dict[str, Any]) -> None:
    for (_, exp_name, exp_posix, exp_suffix), meta in zip(
        ctx["path_cases"], ctx["meta_results"], strict=True
    ):
        assert meta.filename == exp_name, f"got {meta.filename!r}, expected {exp_name!r}"
        assert meta.resource_location == exp_posix, (
            f"got {meta.resource_location!r}, expected {exp_posix!r}"
        )
        assert meta.file_format == exp_suffix


@then("the metadata should preserve the exact Unicode filename and non-zero size")
def then_unicode_metadata_ok(ctx: dict[str, Any]) -> None:
    meta = ctx["meta"]
    assert meta.filename == ctx["target"].name
    assert meta.file_size > 0
    assert meta.file_format == ".md"


@then("no UnicodeEncodeError should be raised")
def then_no_unicode_encode_error(ctx: dict[str, Any]) -> None:
    assert ctx["encode_error"] is None


@then("neither Windows user path should remain in the sanitized output")
def then_no_windows_paths_remain(ctx: dict[str, Any]) -> None:
    sanitized: str = ctx["sanitized"]
    assert "JaneDoe" not in sanitized
    assert "JohnSmith" not in sanitized
    assert r"C:\Users" not in sanitized
    assert "C:/Users" not in sanitized
    assert "C:[REDACTED_PATH]" not in sanitized


@then(parsers.parse('the sanitized output should replace the full Windows path with "{marker}"'))
def then_full_windows_path_replaced(ctx: dict[str, Any], marker: str) -> None:
    sanitized: str = ctx["sanitized"]
    assert "AliceWonder" not in sanitized
    assert "C:/Users" not in sanitized
    assert marker in sanitized


@then("the accented Windows user path should not remain in the sanitized output")
def then_accented_windows_path_scrubbed(ctx: dict[str, Any]) -> None:
    sanitized: str = ctx["sanitized"]
    assert "JoséMüller" not in sanitized
    assert "éMüller" not in sanitized
    assert "notes.md" not in sanitized
    assert "[REDACTED_PATH]" in sanitized


@then("the spec file should be written cleanly as valid UTF-8 text")
def then_spec_file_written_utf8(ctx: dict[str, Any]) -> None:
    spec_path: Path = ctx["spec_path"]
    assert spec_path.exists()
    content = spec_path.read_text(encoding="utf-8")
    assert "Analysis(" in content


@then("CheckpointService should skip the document without re-syncing it")
def then_checkpoint_skipped(ctx: dict[str, Any]) -> None:
    assert ctx["stats"]["skipped_count"] == 1
    assert ctx["stats"]["success_count"] == 0
    assert ctx["called"] == []
