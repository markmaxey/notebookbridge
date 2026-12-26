"""BDD step definitions for Cap 40 edge-case and fault-matrix verification."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import (
    BrowserRuntimeMissingError,
    DocumentCorruptedError,
    LegacyDocumentFormatError,
)
from notebookbridge.domain.models import SourceDocument
from notebookbridge.extractors.parsers import (
    DocxParser,
    PDFParser,
    PptxParser,
    TextParser,
    XlsxParser,
    _format_markdown_table,
    parse_document,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.browser_runtime import (
    BrowserRuntimeResolver,
    detect_os_default_browser,
)
from notebookbridge.utils import cloud_placeholders as cp_mod
from notebookbridge.utils.cloud_placeholders import (
    FILE_ATTRIBUTE_OFFLINE,
    FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
    FILE_ATTRIBUTE_RECALL_ON_OPEN,
    UF_DATALESS,
    hydrate_cloud_placeholder_result,
    is_cloud_only_placeholder,
    scan_local_folder,
    scan_local_paths,
)

if TYPE_CHECKING:
    from collections.abc import Callable

FEATURE_PATH = "../../features/sources_discovery/cap40_edge_and_fault_matrix.feature"
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Mutable per-scenario context dictionary."""
    return {}


# --- Scenarios ---


@scenario(
    FEATURE_PATH,
    "Missing string paths raise FileNotFoundError across text and binary parsers",
)
def test_missing_string_paths_raise_file_not_found() -> None:
    """TD-007: Missing string paths raise FileNotFoundError in text and binary parsers."""


@scenario(
    FEATURE_PATH,
    "Markdown table formatting escapes pipes and normalizes CRLF and LF newlines",
)
def test_markdown_table_escapes_pipes_and_normalizes_newlines() -> None:
    """TD-008: Pipe escaping, CRLF/LF normalization, empty cells, and ragged row padding."""


@scenario(
    FEATURE_PATH,
    "Malformed, empty, and truncated binary inputs raise expected parser errors",
)
def test_malformed_binary_inputs_raise_corrupted_error() -> None:
    """Zero-byte, random, and truncated binary payloads raise expected errors."""


@scenario(
    FEATURE_PATH,
    "Recursive folder scan respects max_depth and returns sorted relative paths",
)
def test_recursive_folder_scan_respects_max_depth() -> None:
    """TD-024: _collect_local_files enforces max_depth and sorts relative paths."""


@scenario(
    FEATURE_PATH,
    "Folder scan guards against symlink cycles and skips symlinks",
)
def test_folder_scan_guards_against_symlink_cycles() -> None:
    """TD-024: Symlinks and cyclic directory symlinks are skipped without looping."""


@scenario(
    FEATURE_PATH,
    "Folder scan skips unreadable directories without aborting remaining scan",
)
def test_folder_scan_skips_unreadable_directories() -> None:
    """TD-024: PermissionError on a subdir skips without aborting sibling scans."""


@scenario(
    FEATURE_PATH,
    "Mixed local scan isolates legacy doc and placeholders with low-yield PDF warnings",
)
def test_mixed_local_scan_isolates_legacy_and_placeholders() -> None:
    """TD-024: Mixed scan handles .doc, placeholder, text, and low-yield PDF."""


@scenario(
    FEATURE_PATH,
    "Default browser detection handles corrupt Windows UserChoice ProgIds",
)
def test_default_browser_detection_handles_corrupt_prog_ids() -> None:
    """Unknown/corrupt UserChoice ProgIds and bad preferences fall back safely."""


@scenario(
    FEATURE_PATH,
    "BrowserRuntimeResolver falls back across channels and cached Chromium",
)
def test_browser_runtime_resolver_fallback_chain() -> None:
    """Channel fallback order differs on win32 vs linux and falls back to cache."""


@scenario(
    FEATURE_PATH,
    "Launch persistent context raises when missing and falls back to cache",
)
def test_launch_persistent_context_missing_and_fallback() -> None:
    """Missing runtime raises; channel failure retries cache or re-raises."""


@scenario(
    FEATURE_PATH,
    "Browser runtime install raises on failure and ignores MEIPASS path",
)
def test_browser_runtime_install_and_meipass_guard() -> None:
    """MEIPASS path is ignored and non-zero install raises BrowserRuntimeMissingError."""


@scenario(
    FEATURE_PATH,
    "Placeholder detection covers Win32 flags, BSD flag, suffix, and errors",
)
def test_placeholder_detection_matrix() -> None:
    """Placeholder detection covers suffix, Win32, BSD, OSError, missing, and regular."""


@scenario(
    FEATURE_PATH,
    "Hydration prechecks handle cancel, deadline, missing, regular, and suffix",
)
def test_hydration_prechecks_matrix() -> None:
    """hydrate_cloud_placeholder_result prechecks return exact statuses."""


@scenario(
    FEATURE_PATH,
    "Hydration read and verification handle timeout, OSError, and incomplete files",
)
def test_hydration_read_and_verify_matrix() -> None:
    """Hydration read and post-read verification handle all fault and success paths."""


@scenario(
    FEATURE_PATH,
    "Local folder and path scanning filter extensions and skip stat errors",
)
def test_local_folder_and_path_scanning_matrix() -> None:
    """Folder/path scanning handle missing dirs, extensions, hydration, and stat errors."""


# --- Step Definitions: parsers.py ---


@given("missing file paths for txt, md, pdf, docx, pptx, and xlsx formats")
def given_missing_file_paths(ctx: dict[str, Any], tmp_path: Path) -> None:
    base = tmp_path / "does_not_exist"
    ctx["cases"] = [
        ("txt", str(base / "missing.txt"), TextParser()),
        ("md", str(base / "missing.md"), TextParser()),
        ("pdf", str(base / "missing.pdf"), PDFParser()),
        ("docx", str(base / "missing.docx"), DocxParser()),
        ("pptx", str(base / "missing.pptx"), PptxParser()),
        ("xlsx", str(base / "missing.xlsx"), XlsxParser()),
    ]


@when("each parser and format-hinted parse_document receives its missing path")
def when_parsers_receive_missing_paths(ctx: dict[str, Any]) -> None:
    outcomes: list[tuple[str, str, BaseException | None]] = []
    for fmt, missing_path, parser in ctx["cases"]:
        try:
            parser.parse(missing_path)
            outcomes.append((type(parser).__name__, fmt, None))
        except Exception as exc:  # noqa: BLE001
            outcomes.append((type(parser).__name__, fmt, exc))

        try:
            parse_document(missing_path, format_hint=fmt)
            outcomes.append(("parse_document", fmt, None))
        except Exception as exc:  # noqa: BLE001
            outcomes.append(("parse_document", fmt, exc))
    ctx["outcomes"] = outcomes


@then("every call raises FileNotFoundError")
def then_every_call_raises_file_not_found(ctx: dict[str, Any]) -> None:
    failures = [
        f"{caller}({fmt}) raised {type(exc).__name__}: {exc}"
        for caller, fmt, exc in ctx["outcomes"]
        if not isinstance(exc, FileNotFoundError)
    ]
    assert not failures, "\n".join(failures)


@given("table rows with pipes, LF and CRLF newlines, empty cells, and ragged widths")
def given_edge_case_table_rows(ctx: dict[str, Any]) -> None:
    ctx["rows"] = [
        ["Header|A", "Header\nB", "Header\r\nC"],
        ["val|1", "line1\r\nline2"],
        ["", "", ""],
        ["x", "multi\nline\ntext", ""],
    ]
    ctx["empty_rows"] = [["", "  "], ["", ""]]


@when("_format_markdown_table formats the edge-case rows")
def when_format_edge_case_table(ctx: dict[str, Any]) -> None:
    ctx["markdown"] = _format_markdown_table(ctx["rows"])
    ctx["empty_markdown"] = _format_markdown_table(ctx["empty_rows"])


@then("pipes are escaped, no CR remains, and column counts match the widest row")
def then_markdown_table_is_properly_escaped(ctx: dict[str, Any]) -> None:
    md: str = ctx["markdown"]
    assert ctx["empty_markdown"] == ""
    assert "\r" not in md
    lines = md.splitlines()
    # Header + separator + 2 non-empty data rows
    assert len(lines) == 4
    assert r"Header\|A" in lines[0]
    assert "Header B" in lines[0]
    assert "Header C" in lines[0]
    assert r"val\|1" in lines[2]
    assert "line1 line2" in lines[2]
    assert lines[2].endswith("|  |")
    assert "multi line text" in lines[3]
    for line in lines:
        assert line.startswith("| ")
        assert line.endswith(" |")
        # Unescaped pipe count must be 4 (3 columns -> 4 delimiters)
        unescaped = line.replace(r"\|", "")
        assert unescaped.count("|") == 4


@given("zero-byte, random-byte, and truncated magic-header payloads")
def given_malformed_binary_payloads(ctx: dict[str, Any]) -> None:
    ctx["payloads"] = [
        ("empty", b""),
        ("random", b"\x89\xfe\x12\x34\x99\x00\xab\xcd" * 8),
        ("truncated_zip", b"PK\x03\x04\x14\x00"),
        ("truncated_pdf", b"%PDF-1.7\n%\xe2\xe3"),
        ("truncated_ole2", OLE2_MAGIC + b"\x00\x00"),
    ]
    ctx["parsers"] = [DocxParser(), PptxParser(), XlsxParser(), PDFParser()]


@when("DocxParser, PptxParser, XlsxParser, and PDFParser parse each payload")
def when_parsers_parse_malformed_payloads(ctx: dict[str, Any]) -> None:
    outcomes: list[tuple[str, str, BaseException | None]] = []
    for parser in ctx["parsers"]:
        for name, payload in ctx["payloads"]:
            try:
                parser.parse(payload)
                outcomes.append((type(parser).__name__, name, None))
            except Exception as exc:  # noqa: BLE001
                outcomes.append((type(parser).__name__, name, exc))
    ctx["outcomes"] = outcomes


@then(
    "malformed payloads raise DocumentCorruptedError and OLE2 DOCX raises LegacyDocumentFormatError"
)
def then_every_parse_raises_corrupted_error(ctx: dict[str, Any]) -> None:
    failures: list[str] = []
    for parser_name, payload_name, exc in ctx["outcomes"]:
        expected: type[BaseException] = (
            LegacyDocumentFormatError
            if parser_name == "DocxParser" and payload_name == "truncated_ole2"
            else DocumentCorruptedError
        )
        if not isinstance(exc, expected):
            failures.append(
                f"{parser_name}({payload_name}) raised {type(exc).__name__}: {exc} "
                f"(expected {expected.__name__})"
            )
    assert not failures, "\n".join(failures)


# --- Step Definitions: universal_app.py (TD-024) ---


@given("a nested directory tree spanning three levels with text files at each depth")
def given_nested_tree(ctx: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "tree"
    (root / "sub_a" / "deep").mkdir(parents=True)
    (root / "sub_b").mkdir(parents=True)
    (root / "root_note.txt").write_text("root", encoding="utf-8")
    (root / "sub_a" / "a_note.txt").write_text("a", encoding="utf-8")
    (root / "sub_a" / "deep" / "deep_note.txt").write_text("deep", encoding="utf-8")
    (root / "sub_b" / "b_note.txt").write_text("b", encoding="utf-8")
    ctx["root"] = root


@when("the app collects local files with max_depth values 0, 1, 2, and 3")
def when_collect_with_depths(ctx: dict[str, Any]) -> None:
    root: Path = ctx["root"]
    ctx["results"] = {
        depth: [
            p.relative_to(root).as_posix()
            for p in NotebookBridgeUniversalApp._collect_local_files(  # noqa: SLF001
                root, max_depth=depth
            )
        ]
        for depth in (0, 1, 2, 3)
    }


@then("each scan returns only the files within that depth in sorted relative order")
def then_depth_results_match(ctx: dict[str, Any]) -> None:
    results: dict[int, list[str]] = ctx["results"]
    assert results[0] == []
    assert results[1] == ["root_note.txt"]
    assert results[2] == ["root_note.txt", "sub_a/a_note.txt", "sub_b/b_note.txt"]
    assert results[3] == [
        "root_note.txt",
        "sub_a/a_note.txt",
        "sub_a/deep/deep_note.txt",
        "sub_b/b_note.txt",
    ]


@given("a directory with a real file, a file symlink, and a cyclic directory symlink")
def given_symlink_cycle_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    root = tmp_path / "cyclic_root"
    root.mkdir()
    real_file = root / "real.txt"
    real_file.write_text("real content", encoding="utf-8")
    (root / "file_link.txt").symlink_to(real_file)
    (root / "loop_dir").symlink_to(root)
    ctx["root"] = root


@when("the app collects local files recursively with max_depth 5")
def when_collect_cyclic_dir(ctx: dict[str, Any]) -> None:
    root: Path = ctx["root"]
    ctx["collected"] = [
        p.relative_to(root).as_posix()
        for p in NotebookBridgeUniversalApp._collect_local_files(root, max_depth=5)  # noqa: SLF001
    ]


@then("the scan terminates without looping and returns only the real file")
def then_only_real_file_collected(ctx: dict[str, Any]) -> None:
    assert ctx["collected"] == ["real.txt"]


@given("a root directory with an unreadable subdirectory and a readable subdirectory")
def given_unreadable_subdir(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "perm_root"
    blocked = root / "blocked"
    readable = root / "readable"
    blocked.mkdir(parents=True)
    readable.mkdir(parents=True)
    (blocked / "secret.txt").write_text("secret", encoding="utf-8")
    (readable / "ok.txt").write_text("ok", encoding="utf-8")

    orig_iterdir = Path.iterdir

    def fake_iterdir(self: Path) -> Any:
        if self == blocked:
            msg = "Permission denied"
            raise PermissionError(msg)
        return orig_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", fake_iterdir)
    ctx["root"] = root


@when("the app collects local files recursively with max_depth 2")
def when_collect_unreadable_dir(ctx: dict[str, Any]) -> None:
    root: Path = ctx["root"]
    ctx["collected"] = [
        p.relative_to(root).as_posix()
        for p in NotebookBridgeUniversalApp._collect_local_files(root, max_depth=2)  # noqa: SLF001
    ]


@then("the scan skips the unreadable subdirectory and returns readable files")
def then_unreadable_skipped(ctx: dict[str, Any]) -> None:
    assert ctx["collected"] == ["readable/ok.txt"]


@given("a folder with valid text, legacy doc, placeholder, and low-yield PDF files")
def given_mixed_local_folder(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "mixed"
    folder.mkdir()
    (folder / "notes.txt").write_text("Readable notes content for scanning.", encoding="utf-8")
    (folder / "legacy.doc").write_bytes(OLE2_MAGIC + b"\x00" * 64)
    (folder / "cloud.pdf.onedrive_placeholder").write_bytes(b"")
    (folder / "scan.pdf").write_bytes(b"%PDF-1.4 minimal placeholder bytes")

    app = NotebookBridgeUniversalApp(headless=True)
    orig_parse = app._parse_local_source_file  # noqa: SLF001

    def fake_parse(file_path: Path, parser: Any, ocr_adapter: Any) -> SourceDocument:
        if file_path.name == "legacy.doc":
            msg = "Legacy .doc binary format is unsupported"
            raise LegacyDocumentFormatError(msg)
        if file_path.name == "scan.pdf":
            meta = SimpleNamespace(
                title="scan",
                source_url="",
                author=None,
                created_at=None,
                breadcrumbs=[],
                resource_location=str(file_path),
                low_yield_pdf=True,
                fidelity_warnings=["Low text yield detected"],
                page_count=3,
            )
            return SourceDocument(
                id="doc_scan_pdf",
                title="scan",
                content="tiny ocr",
                metadata=meta,  # type: ignore[arg-type]
            )
        return orig_parse(file_path, parser, ocr_adapter)

    monkeypatch.setattr(app, "_parse_local_source_file", fake_parse)
    ctx["app"] = app
    ctx["folder"] = folder


@when("the app loads candidate sources from the folder")
def when_app_loads_mixed_folder(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.load_candidate_sources_from_path(str(ctx["folder"]), update_ui=False, max_depth=1)


@then("legacy doc and placeholder are skipped while text and low-yield PDF load")
def then_mixed_folder_results(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    skipped_names = {p.name for p in app._skipped_placeholders}  # noqa: SLF001
    assert skipped_names == {"legacy.doc", "cloud.pdf.onedrive_placeholder"}
    candidates = app.get_candidate_sources()
    by_name = {Path(c["path_or_url"]).name: c for c in candidates}
    assert "notes.txt" in by_name
    assert "scan.pdf" in by_name
    assert by_name["scan.pdf"]["low_yield_pdf"] is True
    assert by_name["scan.pdf"]["fidelity_warnings"] == ["Low text yield detected"]
    assert by_name["scan.pdf"]["page_count"] == 3


# --- Step Definitions: browser_runtime.py ---


@given("unexpected, corrupt, and valid UserChoice ProgIds and bad preferences")
def given_prog_id_matrix(ctx: dict[str, Any]) -> None:
    ctx["cases"] = [
        ("auto", lambda: "MSEdgeHTM", ("msedge", "chrome")),
        ("auto", lambda: "  msedgehtm.extra ", ("msedge", "chrome")),
        ("auto", lambda: "ChromeHTML", ("chrome", "msedge")),
        ("auto", lambda: None, ("chrome", "msedge")),
        ("auto", lambda: "", ("chrome", "msedge")),
        ("auto", lambda: "   ", ("chrome", "msedge")),
        ("auto", lambda: "FirefoxURL-308046B0AF4A39CB", ("chrome", "msedge")),
        ("auto", lambda: "Corrupt\x00ProgId", ("chrome", "msedge")),
        ("safari", lambda: "MSEdgeHTM", ("msedge", "chrome")),
        ("msedge", lambda: "ChromeHTML", ("msedge", "chrome")),
        ("chrome", lambda: "MSEdgeHTM", ("chrome", "msedge")),
    ]


@when("detect_os_default_browser resolves the channel ordering")
def when_detect_default_browser(ctx: dict[str, Any]) -> None:
    ctx["results"] = [
        (pref, expected, detect_os_default_browser(pref, prog_id_reader=reader))
        for pref, reader, expected in ctx["cases"]
    ]


@then("MSEdgeHTM selects msedge first and unknown or corrupt values pick chrome first")
def then_default_browser_matches(ctx: dict[str, Any]) -> None:
    for pref, expected, actual in ctx["results"]:
        assert actual == expected, f"pref={pref!r}: expected {expected}, got {actual}"


@given("win32 and linux hosts with varying Edge, Chrome, and cached Chromium states")
def given_browser_host_matrix(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache_with_chromium = tmp_path / "cache_full"
    (cache_with_chromium / "chromium-1200").mkdir(parents=True)
    empty_cache = tmp_path / "cache_empty"
    empty_cache.mkdir()

    def make_finder(mapping: dict[str, Path | None]) -> Callable[[str], Path | None]:
        return mapping.get

    edge_exe = tmp_path / "msedge"
    chrome_exe = tmp_path / "chrome"

    ctx["monkeypatch"] = monkeypatch
    ctx["cases"] = [
        ("win32", {"msedge": edge_exe, "chrome": chrome_exe}, empty_cache, "system_chrome"),
        ("win32", {"msedge": edge_exe, "chrome": None}, empty_cache, "system_edge"),
        ("win32", {"msedge": None, "chrome": None}, cache_with_chromium, "playwright_cache"),
        ("win32", {"msedge": None, "chrome": None}, empty_cache, None),
        ("linux", {"msedge": edge_exe, "chrome": chrome_exe}, empty_cache, "system_chrome"),
        ("linux", {"msedge": edge_exe, "chrome": None}, empty_cache, "system_edge"),
        ("linux", {"msedge": None, "chrome": None}, cache_with_chromium, "playwright_cache"),
        ("linux", {"msedge": None, "chrome": None}, empty_cache, None),
    ]
    ctx["make_finder"] = make_finder


@when("detect_available_runtime probes each host configuration")
def when_probe_host_configs(ctx: dict[str, Any]) -> None:
    monkeypatch: pytest.MonkeyPatch = ctx["monkeypatch"]
    make_finder = ctx["make_finder"]
    results: list[tuple[str | None, str | None]] = []
    for platform_name, mapping, cache_dir, expected_source in ctx["cases"]:
        monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(cache_dir))
        resolver = BrowserRuntimeResolver(
            platform_name=platform_name,
            executable_finder=make_finder(mapping),
            prog_id_reader=lambda: None,
        )
        candidate = resolver.detect_available_runtime()
        results.append((expected_source, candidate.source if candidate else None))
    ctx["results"] = results


@then("win32 prefers chrome then msedge then cache and linux prefers chrome first")
def then_fallback_chain_matches(ctx: dict[str, Any]) -> None:
    for expected, actual in ctx["results"]:
        assert actual == expected


@given("resolvers with missing runtime, failing channel with cache, and no cache")
def given_launch_resolvers(ctx: dict[str, Any], tmp_path: Path) -> None:
    empty_cache = tmp_path / "empty_browsers"
    empty_cache.mkdir()
    full_cache = tmp_path / "full_browsers"
    (full_cache / "chromium-9999").mkdir(parents=True)
    ctx["empty_cache"] = empty_cache
    ctx["full_cache"] = full_cache
    ctx["profile_dir"] = tmp_path / "profile"


@when("launch_persistent_context is invoked on each resolver")
def when_launch_on_each_resolver(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Missing runtime
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(ctx["empty_cache"]))
    missing_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _ch: None,
    )
    try:
        missing_resolver.launch_persistent_context(MagicMock(), ctx["profile_dir"], headless=True)
        ctx["missing_exc"] = None
    except BrowserRuntimeMissingError as exc:
        ctx["missing_exc"] = exc

    # 2. Failing system channel WITH cached Chromium fallback
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(ctx["full_cache"]))
    calls_with_cache: list[dict[str, Any]] = []
    sentinel_ctx = MagicMock()

    def launch_with_fallback(**kwargs: Any) -> Any:
        calls_with_cache.append(dict(kwargs))
        if "channel" in kwargs:
            msg = "channel crashed"
            raise RuntimeError(msg)
        return sentinel_ctx

    pw_fallback = SimpleNamespace(
        chromium=SimpleNamespace(launch_persistent_context=launch_with_fallback)
    )
    fallback_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda ch: Path("/usr/bin/chrome") if ch == "chrome" else None,
    )
    ctx["fallback_result"] = fallback_resolver.launch_persistent_context(
        pw_fallback, ctx["profile_dir"], headless=True
    )
    ctx["fallback_sentinel"] = sentinel_ctx
    ctx["fallback_calls"] = calls_with_cache

    # 3. Failing system channel WITHOUT cached Chromium
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(ctx["empty_cache"]))

    def launch_always_fail(**_kwargs: Any) -> Any:
        msg = "no fallback available"
        raise RuntimeError(msg)

    pw_fail = SimpleNamespace(
        chromium=SimpleNamespace(launch_persistent_context=launch_always_fail)
    )
    try:
        fallback_resolver.launch_persistent_context(pw_fail, ctx["profile_dir"], headless=True)
        ctx["uncached_exc"] = None
    except RuntimeError as exc:
        ctx["uncached_exc"] = exc


@then("missing raises BrowserRuntimeMissingError, cache retries, and uncached re-raises")
def then_launch_outcomes_match(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["missing_exc"], BrowserRuntimeMissingError)
    assert ctx["fallback_result"] is ctx["fallback_sentinel"]
    assert len(ctx["fallback_calls"]) == 2
    assert ctx["fallback_calls"][0]["channel"] == "chrome"
    assert "channel" not in ctx["fallback_calls"][1]
    assert isinstance(ctx["uncached_exc"], RuntimeError)
    assert "no fallback available" in str(ctx["uncached_exc"])


@given("PLAYWRIGHT_BROWSERS_PATH inside sys._MEIPASS and a failing command runner")
def given_meipass_and_failing_runner(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_meipass = tmp_path / "meipass_tmp"
    fake_meipass.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(fake_meipass), raising=False)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(fake_meipass / "ms-playwright"))

    persistent_root = tmp_path / "persistent_cache"
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime.platformdirs.user_cache_dir",
        lambda _app: str(persistent_root),
    )

    progress_msgs: list[str] = []
    captured_envs: list[dict[str, str]] = []

    def _failing_runner(_cmd: list[str], env: dict[str, str]) -> int:
        captured_envs.append(dict(env))
        return 2

    resolver = BrowserRuntimeResolver(
        platform_name="linux",
        command_runner=_failing_runner,
    )
    ctx["resolver"] = resolver
    ctx["fake_meipass"] = fake_meipass
    ctx["expected_dir"] = persistent_root / "ms-playwright"
    ctx["progress_msgs"] = progress_msgs
    ctx["captured_envs"] = captured_envs
    ctx["prev_pw_path"] = os.environ["PLAYWRIGHT_BROWSERS_PATH"]


@when("resolve_browsers_dir and install_playwright_chromium are called")
def when_resolve_and_install(ctx: dict[str, Any]) -> None:
    resolver: BrowserRuntimeResolver = ctx["resolver"]
    ctx["resolved_dir"] = resolver.resolve_browsers_dir()
    try:
        resolver.install_playwright_chromium(progress_callback=ctx["progress_msgs"].append)
        ctx["install_exc"] = None
    except BrowserRuntimeMissingError as exc:
        ctx["install_exc"] = exc


@then("MEIPASS is ignored and non-zero install raises BrowserRuntimeMissingError")
def then_meipass_ignored_and_install_raises(ctx: dict[str, Any]) -> None:
    assert ctx["resolved_dir"] == ctx["expected_dir"]
    assert not str(ctx["resolved_dir"]).startswith(str(ctx["fake_meipass"]))
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == ctx["prev_pw_path"]
    assert ctx["captured_envs"][0]["PLAYWRIGHT_BROWSERS_PATH"] == str(ctx["expected_dir"])
    assert isinstance(ctx["install_exc"], BrowserRuntimeMissingError)
    assert "exit 2" in str(ctx["install_exc"])
    assert len(ctx["progress_msgs"]) == 1


# --- Step Definitions: cloud_placeholders.py ---


@given("suffix, Win32, BSD, stat OSError, missing, and regular file paths")
def given_placeholder_detection_paths(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suffix_file = tmp_path / "deck.pptx.onedrive_placeholder"
    suffix_file.write_bytes(b"")
    win_offline = tmp_path / "win_offline.pdf"
    win_recall_open = tmp_path / "win_recall_open.pdf"
    win_recall_data = tmp_path / "win_recall_data.pdf"
    bsd_dataless = tmp_path / "icloud_dataless.pdf"
    stat_error = tmp_path / "stat_error.pdf"
    missing = tmp_path / "missing.pdf"
    regular_small = tmp_path / "small.txt"
    regular_small.write_text("hi", encoding="utf-8")
    regular_empty = tmp_path / "empty.txt"
    regular_empty.write_bytes(b"")

    orig_stat = Path.stat
    fake_stats: dict[Path, Any] = {
        win_offline: SimpleNamespace(st_file_attributes=FILE_ATTRIBUTE_OFFLINE, st_flags=0),
        win_recall_open: SimpleNamespace(
            st_file_attributes=FILE_ATTRIBUTE_RECALL_ON_OPEN, st_flags=0
        ),
        win_recall_data: SimpleNamespace(
            st_file_attributes=FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS, st_flags=0
        ),
        bsd_dataless: SimpleNamespace(st_file_attributes=0, st_flags=UF_DATALESS),
    }

    def fake_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == stat_error:
            msg = "stat failed"
            raise OSError(msg)
        if self in fake_stats:
            return fake_stats[self]
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fake_stat)
    ctx["cases"] = [
        (suffix_file, True),
        (win_offline, True),
        (win_recall_open, True),
        (win_recall_data, True),
        (bsd_dataless, True),
        (stat_error, False),
        (missing, False),
        (regular_small, False),
        (regular_empty, False),
    ]


@when("is_cloud_only_placeholder inspects each path")
def when_inspect_placeholders(ctx: dict[str, Any]) -> None:
    ctx["results"] = [(p.name, exp, is_cloud_only_placeholder(p)) for p, exp in ctx["cases"]]


@then("only suffix and cloud-flagged paths return True")
def then_placeholder_detection_matches(ctx: dict[str, Any]) -> None:
    for name, expected, actual in ctx["results"]:
        assert actual is expected, f"{name}: expected {expected}, got {actual}"


@given("cancel, expired deadline, missing, regular, and suffix placeholder inputs")
def given_hydration_precheck_inputs(ctx: dict[str, Any], tmp_path: Path) -> None:
    regular = tmp_path / "regular.txt"
    regular.write_text("ready", encoding="utf-8")
    missing = tmp_path / "absent.txt"
    suffix_ph = tmp_path / "doc.pdf.onedrive_placeholder"
    suffix_ph.write_bytes(b"")
    cancel = threading.Event()
    cancel.set()
    ctx["cases"] = [
        ("cancelled", regular, {"cancel_event": cancel}, "cancelled", False),
        (
            "deadline",
            regular,
            {"batch_deadline": time.monotonic() - 1.0},
            "deadline_exceeded",
            False,
        ),
        ("missing", missing, {}, "missing", False),
        ("regular", regular, {}, "hydrated", True),
        ("suffix", suffix_ph, {}, "placeholder", False),
    ]


@when("hydrate_cloud_placeholder_result runs on each input")
def when_run_prechecks(ctx: dict[str, Any]) -> None:
    ctx["results"] = [
        (label, exp_status, exp_ok, hydrate_cloud_placeholder_result(path, **kwargs))
        for label, path, kwargs, exp_status, exp_ok in ctx["cases"]
    ]


@then("each returns the expected HydrationResult status and boolean value")
def then_precheck_results_match(ctx: dict[str, Any]) -> None:
    for label, exp_status, exp_ok, res in ctx["results"]:
        assert res.status == exp_status, f"{label}: expected {exp_status}, got {res.status}"
        assert bool(res) is exp_ok


@given("cloud paths simulating timeout, OSError, empty, cancel, and success paths")
def given_hydration_fault_scenarios(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx["tmp_path"] = tmp_path
    ctx["monkeypatch"] = monkeypatch


@when("hydrate_cloud_placeholder_result runs with raise_on_error False and True")
def when_run_hydration_fault_scenarios(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    monkeypatch: pytest.MonkeyPatch = ctx["monkeypatch"]
    results: dict[str, Any] = {}

    f = tmp_path / "cloud.pdf"
    f.write_bytes(b"data")

    # 1. Read timeout
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: True)

    def slow_read(_p: Path) -> bytes:
        time.sleep(0.2)
        return b"x"

    monkeypatch.setattr(cp_mod, "_read_first_byte", slow_read)
    results["timeout"] = hydrate_cloud_placeholder_result(f, timeout_s=0.02)

    # 2. Read OSError (raise_on_error False and True)
    def err_read(_p: Path) -> bytes:
        msg = "network down"
        raise OSError(msg)

    monkeypatch.setattr(cp_mod, "_read_first_byte", err_read)
    results["read_error"] = hydrate_cloud_placeholder_result(f, raise_on_error=False)
    try:
        hydrate_cloud_placeholder_result(f, raise_on_error=True)
        results["read_error_raised"] = False
    except OSError:
        results["read_error_raised"] = True

    # 3. Still a placeholder after successful read
    monkeypatch.setattr(cp_mod, "_read_first_byte", lambda _p: b"x")
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: True)
    results["still_placeholder"] = hydrate_cloud_placeholder_result(f)

    # 4. Empty file after hydration
    empty = tmp_path / "empty_after.pdf"
    empty.write_bytes(b"")
    ph_states = iter([True, False])
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: next(ph_states))
    results["incomplete"] = hydrate_cloud_placeholder_result(empty)

    # 5. Post-read stat OSError (raise_on_error False and True)
    orig_stat = Path.stat

    def flaky_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == f:
            msg = "verify stat failed"
            raise OSError(msg)
        return orig_stat(self, *args, **kwargs)

    ph_states = iter([True, False])
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: next(ph_states))
    monkeypatch.setattr(Path, "stat", flaky_stat)
    results["verify_error"] = hydrate_cloud_placeholder_result(f, raise_on_error=False)

    ph_states = iter([True, False])
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: next(ph_states))
    try:
        hydrate_cloud_placeholder_result(f, raise_on_error=True)
        results["verify_error_raised"] = False
    except OSError:
        results["verify_error_raised"] = True

    monkeypatch.setattr(Path, "stat", orig_stat)

    # 6. Cancelled after read completes
    cancel = threading.Event()

    def read_then_cancel(_p: Path) -> bytes:
        cancel.set()
        return b"x"

    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: True)
    monkeypatch.setattr(cp_mod, "_read_first_byte", read_then_cancel)
    results["post_read_cancel"] = hydrate_cloud_placeholder_result(f, cancel_event=cancel)

    # 7. Successful hydration with progress callback
    msgs: list[str] = []
    ph_states = iter([True, False])
    monkeypatch.setattr(cp_mod, "is_cloud_only_placeholder", lambda _p: next(ph_states))
    monkeypatch.setattr(cp_mod, "_read_first_byte", lambda _p: b"x")
    results["success"] = hydrate_cloud_placeholder_result(f, progress_callback=msgs.append)
    results["progress_msgs"] = msgs

    ctx["results"] = results


@then("every failure and success path yields the expected status or OSError")
def then_hydration_fault_results_match(ctx: dict[str, Any]) -> None:
    r = ctx["results"]
    assert r["timeout"].status == "timeout"
    assert r["read_error"].status == "error"
    assert isinstance(r["read_error"].error, OSError)
    assert r["read_error_raised"] is True
    assert r["still_placeholder"].status == "timeout"
    assert r["incomplete"].status == "incomplete"
    assert r["verify_error"].status == "error"
    assert isinstance(r["verify_error"].error, OSError)
    assert r["verify_error_raised"] is True
    assert r["post_read_cancel"].status == "cancelled"
    assert r["success"].status == "hydrated"
    assert bool(r["success"]) is True
    assert len(r["progress_msgs"]) == 1


@given("a missing folder, nested files, placeholder, hydration mock, and stat error")
def given_scan_matrix_setup(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "scan_root"
    sub = root / "sub"
    sub.mkdir(parents=True)
    top_txt = root / "top.txt"
    top_txt.write_text("top", encoding="utf-8")
    top_md = root / "top.md"
    top_md.write_text("md", encoding="utf-8")
    nested_txt = sub / "nested.txt"
    nested_txt.write_text("nested", encoding="utf-8")
    ph_file = root / "remote.pdf.onedrive_placeholder"
    ph_file.write_bytes(b"")
    stat_err_file = tmp_path / "stat_boom.txt"
    stat_err_file.write_text("boom", encoding="utf-8")

    orig_stat = Path.stat
    stat_calls = {"count": 0}

    def maybe_fail_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == stat_err_file:
            stat_calls["count"] += 1
            # Let item.is_file() and is_cloud_only_placeholder() succeed; fail st_size lookup.
            if stat_calls["count"] >= 3:
                msg = "stat exploded"
                raise OSError(msg)
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", maybe_fail_stat)
    ctx["missing"] = tmp_path / "does_not_exist"
    ctx["root"] = root
    ctx["ph_file"] = ph_file
    ctx["stat_err_file"] = stat_err_file
    ctx["top_txt"] = top_txt
    ctx["monkeypatch"] = monkeypatch


@when("scan_local_folder and scan_local_paths run with recursive and extension options")
def when_run_scan_matrix(ctx: dict[str, Any]) -> None:
    ctx["missing_res"] = scan_local_folder(ctx["missing"])
    ctx["non_recursive_res"] = scan_local_folder(ctx["root"], recursive=False, extensions={"txt"})
    ctx["recursive_res"] = scan_local_folder(ctx["root"], recursive=True, extensions={".txt"})

    monkeypatch: pytest.MonkeyPatch = ctx["monkeypatch"]
    monkeypatch.setattr(cp_mod, "hydrate_cloud_placeholder", lambda _p, **_kw: True)
    ctx["hydrated_scan"] = scan_local_paths(
        [ctx["ph_file"], ctx["stat_err_file"], ctx["top_txt"], ctx["root"]],
        attempt_hydration=True,
    )


@then("missing returns empty, placeholders are handled, and stat errors are skipped")
def then_scan_matrix_matches(ctx: dict[str, Any]) -> None:
    assert ctx["missing_res"].candidates == []
    assert ctx["missing_res"].skipped_placeholders == []

    nr = ctx["non_recursive_res"]
    assert {c["name"] for c in nr.candidates} == {"top.txt"}
    assert {p.name for p in nr.skipped_placeholders} == {"remote.pdf.onedrive_placeholder"}

    rec = ctx["recursive_res"]
    assert {c["name"] for c in rec.candidates} == {"top.txt", "nested.txt"}
    assert {p.name for p in rec.skipped_placeholders} == {"remote.pdf.onedrive_placeholder"}

    hyd = ctx["hydrated_scan"]
    assert {c["name"] for c in hyd.candidates} == {"remote.pdf.onedrive_placeholder", "top.txt"}
    assert hyd.skipped_placeholders == []
