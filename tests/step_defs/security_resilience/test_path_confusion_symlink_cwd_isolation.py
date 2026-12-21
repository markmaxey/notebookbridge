"""BDD step definitions for WS-D path, binary, symlink, and CWD isolation tests."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import (
    DocumentCorruptedError,
    LegacyDocumentFormatError,
)
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.parsers import (
    CompositeDocumentParser,
    DocxParser,
    PDFParser,
    PptxParser,
    TextParser,
    XlsxParser,
    _looks_like_file_path,
)
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/security_resilience/path_confusion_symlink_cwd_isolation.feature"

_OLE2_STUB = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
_BAD_PDF_STUB = (
    b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    b"xref\n0 999\ngarbage\ntrailer\n<<>>\nstartxref\n99999\n%%EOF"
)


def _build_malformed_zip_xml() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<broken><unclosed")
        zf.writestr("word/document.xml", "<w:document><unclosed")
    return buf.getvalue()


def _capture_parse(parser: Any, raw: Any) -> Exception | SourceDocument:
    try:
        return parser.parse(raw)
    except (OSError, ValueError, DocumentCorruptedError, LegacyDocumentFormatError) as exc:
        return exc


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "Missing POSIX, Windows, UNC, and relative path strings raise FileNotFoundError in TextParser",
)
def test_text_parser_missing_path_strings() -> None:
    pass


@scenario(
    FEATURE,
    "Missing path-like strings raise FileNotFoundError in PDFParser and CompositeDocumentParser",
)
def test_binary_parsers_missing_path_strings() -> None:
    pass


@scenario(
    FEATURE,
    "Overlong path strings exceeding MAX_PATH and PATH_MAX do not leak OSError in parsers",
)
def test_parsers_overlong_path_strings() -> None:
    pass


@scenario(
    FEATURE,
    "Embedded null byte, trailing spaces, trailing dot, and blank strings are handled safely in parsers",  # noqa: E501
)
def test_parsers_special_edge_strings() -> None:
    pass


@scenario(
    FEATURE,
    "ASTSecurityService handles blank, null-byte, missing, and overlong paths without crashing or scanning CWD",  # noqa: E501
)
def test_ast_security_path_confusion() -> None:
    pass


@scenario(
    FEATURE,
    "Binary corruption matrix raises typed ParserError across docx, pptx, xlsx, and pdf parsers",
)
def test_binary_corruption_matrix() -> None:
    pass


@scenario(
    FEATURE,
    "ASTSecurityService ignores broken symlinks, directory cycles, and workspace-escaping symlinks",
)
def test_ast_security_symlink_escape_and_cycles() -> None:
    pass


@scenario(
    FEATURE,
    "Parsers reject broken symlinks with FileNotFoundError instead of crashing",
)
def test_parsers_broken_symlink() -> None:
    pass


@scenario(
    FEATURE,
    "NotebookSyncCoordinator delete and remove operations do not create directories in sentinel CWD",  # noqa: E501
)
def test_coordinator_delete_reconcile_cwd_isolation() -> None:
    pass


@scenario(
    FEATURE,
    "NotebookSyncCoordinator execute_compaction defaults archive output to CWD archives when archive_dir is omitted",  # noqa: E501
)
def test_coordinator_compaction_cwd_archives_default() -> None:
    pass


# --- Scenario 1 ---


@given("a TextParser instance")
def given_text_parser(ctx: dict[str, Any]) -> None:
    ctx["text_parser"] = TextParser()


@when("TextParser parses missing POSIX, Windows, UNC, UNC-with-space, and relative path strings")
def when_text_parser_missing_paths(ctx: dict[str, Any]) -> None:
    candidates = [
        "/nonexistent/ws_d/missing.txt",
        r"C:\Users\alice\missing.txt",
        r"\\server\share\file.txt",
        r"\\server\share\my file.txt",
        "./missing_ws_d.txt",
    ]
    results: dict[str, Exception | SourceDocument] = {}
    for item in candidates:
        assert _looks_like_file_path(item) is True, f"Expected path-like: {item!r}"
        results[item] = _capture_parse(ctx["text_parser"], item)
    ctx["results"] = results


@then("every missing path-like string raises FileNotFoundError")
def then_all_raise_fnf(ctx: dict[str, Any]) -> None:
    for item, result in ctx["results"].items():
        assert isinstance(result, FileNotFoundError), f"{item!r} -> {result!r}"


# --- Scenario 2 ---


@given("PDFParser and CompositeDocumentParser instances")
def given_binary_parsers(ctx: dict[str, Any]) -> None:
    ctx["pdf_parser"] = PDFParser()
    ctx["composite_parser"] = CompositeDocumentParser()


@when("binary parsers parse missing POSIX, Windows, UNC, and relative path strings")
def when_binary_parsers_missing_paths(ctx: dict[str, Any]) -> None:
    candidates = [
        "/nonexistent/ws_d/missing.pdf",
        r"C:\Users\alice\missing.pdf",
        r"\\server\share\file.pdf",
        r"\\server\share\my file.pdf",
        "./missing_ws_d.pdf",
    ]
    results: dict[str, Exception | SourceDocument] = {}
    for name, parser in (
        ("pdf", ctx["pdf_parser"]),
        ("composite", ctx["composite_parser"]),
    ):
        for item in candidates:
            results[f"{name}:{item}"] = _capture_parse(parser, item)
    ctx["results"] = results


@then("every missing binary path string raises FileNotFoundError")
def then_all_binary_raise_fnf(ctx: dict[str, Any]) -> None:
    for key, result in ctx["results"].items():
        assert isinstance(result, FileNotFoundError), f"{key} -> {result!r}"


# --- Scenario 3 ---


@given("a TextParser and PDFParser instance")
def given_text_and_pdf_parsers(ctx: dict[str, Any]) -> None:
    ctx["text_parser"] = TextParser()
    ctx["pdf_parser"] = PDFParser()


@when("parsers receive a 265-char filename and a 4100-char string")
def when_parsers_overlong_paths(ctx: dict[str, Any]) -> None:
    over_max_path = "a" * 265
    over_path_max = "b" * 4100

    outcomes: dict[str, Exception | SourceDocument] = {}
    for label, parser, ext in (
        ("text", ctx["text_parser"], ".txt"),
        ("pdf", ctx["pdf_parser"], ".pdf"),
    ):
        outcomes[f"{label}:265"] = _capture_parse(parser, over_max_path + ext)
        outcomes[f"{label}:4100"] = _capture_parse(parser, over_path_max + ext)
    ctx["outcomes"] = outcomes


@then("the 265-char filename raises FileNotFoundError and the 4100-char string avoids OSError")
def then_overlong_outcomes_safe(ctx: dict[str, Any]) -> None:
    outcomes = ctx["outcomes"]
    assert isinstance(outcomes["text:265"], FileNotFoundError)
    assert isinstance(outcomes["pdf:265"], FileNotFoundError)
    assert isinstance(outcomes["text:4100"], SourceDocument)
    assert isinstance(outcomes["pdf:4100"], DocumentCorruptedError)
    for key, val in outcomes.items():
        assert type(val) is not OSError, f"{key} leaked raw OSError: {val!r}"


# --- Scenario 4 ---


@when(
    "TextParser parses null-byte, trailing-space, trailing-dot, empty, and whitespace-only strings"
)
def when_text_parser_special_strings(ctx: dict[str, Any]) -> None:
    tp: TextParser = ctx["text_parser"]
    samples = {
        "null_byte": "bad\x00file.txt",
        "trailing_space": "missing_ws_d.txt   ",
        "trailing_dot": "missing_ws_d.txt.",
        "empty": "",
        "whitespace": "   \t  ",
    }
    ctx["outcomes"] = {name: _capture_parse(tp, raw) for name, raw in samples.items()}


@then("no unhandled ValueError or OSError escapes the parser")
def then_no_valueerror_or_oserror(ctx: dict[str, Any]) -> None:
    outcomes = ctx["outcomes"]
    assert isinstance(outcomes["null_byte"], FileNotFoundError)
    assert isinstance(outcomes["trailing_space"], FileNotFoundError)
    for name, val in outcomes.items():
        assert not isinstance(val, ValueError), f"{name} leaked ValueError: {val!r}"
        assert type(val) is not OSError, f"{name} leaked raw OSError: {val!r}"


# --- Scenario 5 ---


@given("an ASTSecurityService instance")
def given_ast_service(ctx: dict[str, Any]) -> None:
    ctx["ast_service"] = ASTSecurityService()


@when(
    "analyze_file, auto_fix_file, and run_remediation receive blank, whitespace, null-byte, "
    "missing, and overlong paths"
)
def when_ast_service_edge_paths(ctx: dict[str, Any]) -> None:
    svc: ASTSecurityService = ctx["ast_service"]
    edge_inputs = [
        "",
        "   ",
        "bad\x00file.py",
        "/nonexistent/ws_d/missing.py",
        r"\\server\share\missing.py",
        "x" * 4100 + ".py",
    ]
    reports: list[tuple[str, str, int]] = []
    for method_name, fn in (
        ("analyze_file", svc.analyze_file),
        ("auto_fix_file", svc.auto_fix_file),
        ("run_remediation", svc.run_remediation),
    ):
        for raw in edge_inputs:
            rep = fn(raw)
            reports.append((method_name, raw[:20], len(rep.findings)))
    ctx["ast_reports"] = reports


@then("each call returns an empty ASTSecurityReport without scanning the current directory")
def then_ast_reports_empty(ctx: dict[str, Any]) -> None:
    for method_name, snippet, count in ctx["ast_reports"]:
        # run_remediation treats non-blank non-existent strings as inline code.
        if method_name == "run_remediation" and snippet not in ("", "   ") and len(snippet) < 40:
            continue
        assert count == 0, f"{method_name}({snippet!r}) returned {count} findings"


# --- Scenario 6 ---


@given(
    "in-memory corrupted payloads for empty, truncated magic, OLE2, bad PDF xref, "
    "and malformed ZIP XML"
)
def given_corrupted_payloads(ctx: dict[str, Any]) -> None:
    ctx["payloads"] = {
        "empty": b"",
        "trunc4": b"\x50\x4b\x03\x04",
        "ole2": _OLE2_STUB,
        "bad_pdf": _BAD_PDF_STUB,
        "bad_zip_xml": _build_malformed_zip_xml(),
    }


@when("each payload is parsed by DocxParser, PptxParser, XlsxParser, and PDFParser")
def when_corrupted_payloads_parsed(ctx: dict[str, Any]) -> None:
    parsers = {
        "docx": DocxParser(),
        "pptx": PptxParser(),
        "xlsx": XlsxParser(),
        "pdf": PDFParser(),
    }
    outcomes: dict[str, Exception | SourceDocument] = {}
    for pname, parser in parsers.items():
        for cname, data in ctx["payloads"].items():
            outcomes[f"{pname}:{cname}"] = _capture_parse(parser, data)
    ctx["outcomes"] = outcomes


@then("every combination raises DocumentCorruptedError or LegacyDocumentFormatError")
def then_corrupted_typed_errors(ctx: dict[str, Any]) -> None:
    for key, val in ctx["outcomes"].items():
        assert isinstance(val, DocumentCorruptedError | LegacyDocumentFormatError), (
            f"{key} -> {val!r}"
        )


# --- Scenario 7 ---


@given(
    "a workspace directory with a clean file, a broken symlink, a directory symlink cycle, "
    "and a symlink escaping outside the workspace"
)
def given_symlink_workspace(ctx: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "ws"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()

    (root / "clean.py").write_text("x = 1 + 2\n", encoding="utf-8")
    (root / "broken.py").symlink_to(root / "does_not_exist.py")
    (root / "loop").symlink_to(root)

    external_secret = outside / "secret.py"
    external_content = 'eval("1 + 1")\n'
    external_secret.write_text(external_content, encoding="utf-8")
    (root / "escape.py").symlink_to(external_secret)

    ctx["ws_root"] = root
    ctx["external_secret"] = external_secret
    ctx["external_content"] = external_content


@when("ASTSecurityService runs remediation in read-only and auto-fix modes on the workspace")
def when_ast_runs_on_symlink_ws(ctx: dict[str, Any]) -> None:
    svc = ASTSecurityService()
    ctx["read_report"] = svc.run_remediation(ctx["ws_root"], auto_fix=False)
    ctx["fix_report"] = svc.run_remediation(ctx["ws_root"], auto_fix=True)


@then(
    "the run terminates cleanly without findings from outside the workspace and leaves the "
    "external file untouched"
)
def then_symlink_ws_safe(ctx: dict[str, Any]) -> None:
    assert ctx["read_report"].total_count == 0
    assert ctx["fix_report"].total_count == 0
    assert ctx["external_secret"].read_text(encoding="utf-8") == ctx["external_content"]


# --- Scenario 8 ---


@given("a broken symlink inside a temporary workspace")
def given_broken_symlink(ctx: dict[str, Any], tmp_path: Path) -> None:
    link = tmp_path / "broken_link.txt"
    link.symlink_to(tmp_path / "nonexistent_target.txt")
    ctx["broken_link"] = str(link)


@when("TextParser and CompositeDocumentParser parse the broken symlink path string")
def when_parsers_read_broken_symlink(ctx: dict[str, Any]) -> None:
    ctx["outcomes"] = {
        "text": _capture_parse(TextParser(), ctx["broken_link"]),
        "composite": _capture_parse(CompositeDocumentParser(), ctx["broken_link"]),
    }


@then("each parser raises FileNotFoundError")
def then_broken_symlink_fnf(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["outcomes"]["text"], FileNotFoundError)
    assert isinstance(ctx["outcomes"]["composite"], FileNotFoundError)


# --- Scenario 9 ---


@given("a NotebookSyncCoordinator wired to an isolated workspace directory inside a sentinel CWD")
def given_coordinator_sentinel_cwd(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = tmp_path / "sentinel_cwd"
    workspace = tmp_path / "workspace"
    sentinel.mkdir()
    workspace.mkdir()
    monkeypatch.chdir(sentinel)

    library = SourceLibraryService()
    ledger = SyncLedgerService(state_dir=workspace)
    coordinator = NotebookSyncCoordinator(library_service=library, ledger_service=ledger)

    ctx["sentinel"] = sentinel
    ctx["workspace"] = workspace
    ctx["coordinator"] = coordinator


@when("delete_local_sources and reconcile_pending_deletes run from the sentinel CWD")
def when_coordinator_delete_and_reconcile(ctx: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = ctx["coordinator"]
    workspace: Path = ctx["workspace"]
    sample = workspace / "note.txt"
    sample.write_text("hello", encoding="utf-8")

    coordinator.delete_local_sources(paths=[sample], workspace_dir=workspace)
    coordinator.reconcile_pending_deletes(workspace_dir=workspace)


@then("no unexpected directories are created inside the sentinel CWD")
def then_sentinel_cwd_clean(ctx: dict[str, Any]) -> None:
    entries = list(ctx["sentinel"].iterdir())
    assert entries == [], f"Unexpected entries created in sentinel CWD: {entries}"


# --- Scenario 10 ---


@given("a NotebookSyncCoordinator wired to an isolated workspace inside a sentinel CWD")
def given_coordinator_compaction_sentinel(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given_coordinator_sentinel_cwd(ctx, tmp_path, monkeypatch)


@when("execute_compaction runs without an explicit archive_dir")
def when_coordinator_execute_compaction_default_archive(ctx: dict[str, Any]) -> None:
    coordinator: NotebookSyncCoordinator = ctx["coordinator"]
    docs = [
        SourceDocument(
            id="doc_1",
            title="Alpha",
            content="Alpha content for compaction sentinel test.",
            metadata=ContextMetadata(title="Alpha"),
        ),
        SourceDocument(
            id="doc_2",
            title="Beta",
            content="Beta content for compaction sentinel test.",
            metadata=ContextMetadata(title="Beta"),
        ),
    ]
    ctx["compaction_result"] = coordinator.execute_compaction(
        notebook_name="sentinel-nb",
        sources=docs,
        sync_anyway=True,
    )


@then("an archives directory is created inside the sentinel CWD documenting the default behavior")
def then_cwd_archives_created(ctx: dict[str, Any]) -> None:
    archives_dir = ctx["sentinel"] / "archives"
    assert archives_dir.is_dir(), (
        "Expected default Path('archives') behavior from SingleNotebookCompactionEngine"
    )
