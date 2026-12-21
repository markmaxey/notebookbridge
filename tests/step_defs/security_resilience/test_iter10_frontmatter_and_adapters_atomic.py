"""Step definitions for Iteration 10 frontmatter, atomic replace, and scheduler hardening."""

from __future__ import annotations

import json
import plistlib
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter
from notebookbridge.adapters.playwright_gateway import _atomic_write_bytes as pw_atomic_write_bytes
from notebookbridge.adapters.tray_scheduler import TrayScheduler
from notebookbridge.services.source_library import SourceLibraryService

FEATURE = "../../features/security_resilience/iter10_frontmatter_and_adapters_atomic.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE,
    "OSSchedulerAdapter macOS plist install retries transient PermissionError on replace",
)
def test_os_scheduler_macos_retries_permission_error() -> None:
    """Verify OSSchedulerAdapter._install_macos retries transient PermissionError."""


@scenario(
    FEATURE,
    "Playwright gateway atomic byte write retries transient PermissionError on replace",
)
def test_playwright_atomic_write_retries_permission_error() -> None:
    """Verify playwright_gateway._atomic_write_bytes retries transient PermissionError."""


@scenario(
    FEATURE,
    "SourceLibraryService atomic writes retry transient PermissionError on replace",
)
def test_source_library_atomic_writes_retry_permission_error() -> None:
    """Verify SourceLibraryService atomic writes retry transient PermissionError."""


@scenario(
    FEATURE,
    "SourceLibraryService split_frontmatter tolerates trailing whitespace on opening fence",
)
def test_split_frontmatter_trailing_ws_opening_fence() -> None:
    """Verify _split_frontmatter handles spaces and tabs after opening ---."""


@scenario(
    FEATURE,
    "SourceLibraryService split_frontmatter preserves plain text wrapped in horizontal rules",
)
def test_split_frontmatter_horizontal_rules_plain_text() -> None:
    """Verify _split_frontmatter does not drop plain text between Markdown HRs."""


@scenario(
    FEATURE,
    "SourceLibraryService resolve_blob_document handles non-dict meta JSON gracefully",
)
def test_resolve_blob_document_non_dict_meta() -> None:
    """Verify resolve_blob_document handles non-dict JSON and null metadata safely."""


@scenario(FEATURE, "TrayScheduler rejects infinite interval_seconds on initialization")
def test_tray_scheduler_rejects_inf_interval() -> None:
    """Verify TrayScheduler rejects float('inf') interval_seconds."""


def _make_flaky_replace(failures: int) -> Any:
    """Return a Path.replace replacement that raises PermissionError `failures` times."""
    real_replace = Path.replace
    attempts = {"count": 0}

    def flaky(self: Path, target: Path | str) -> Path:
        attempts["count"] += 1
        if attempts["count"] <= failures:
            msg = "Transient Windows file lock"
            raise PermissionError(msg)
        return real_replace(self, target)

    return flaky, attempts


# --- Scenario 1: OSSchedulerAdapter macOS ---


@given("an OSSchedulerAdapter targeting darwin with a temporary home directory")
def given_macos_scheduler(ctx: dict[str, Any], tmp_path: Path) -> None:
    guard = MagicMock()
    guard.run.return_value = subprocess.CompletedProcess(
        args=["launchctl", "load"],
        returncode=0,
        stdout="",
        stderr="",
    )
    ctx["home"] = tmp_path / "home"
    ctx["adapter"] = OSSchedulerAdapter(
        subprocess_guard=guard,
        platform_name="darwin",
        home_dir=ctx["home"],
    )


@when("install_schedule encounters two transient PermissionError failures on replace")
def when_macos_install_flaky(ctx: dict[str, Any]) -> None:
    flaky, attempts = _make_flaky_replace(2)
    ctx["attempts"] = attempts
    with (
        patch.object(Path, "replace", flaky),
        patch("notebookbridge.adapters.atomic_json_state.threading.Event.wait"),
    ):
        ctx["status"] = ctx["adapter"].install_schedule("daily", command="echo ok")


@then("the launchd plist is written cleanly with zero stray temp files")
def then_plist_written(ctx: dict[str, Any]) -> None:
    plist_path: Path = ctx["home"] / "Library" / "LaunchAgents" / "com.notebookbridge.watch.plist"
    assert ctx["status"].installed is True
    assert ctx["attempts"]["count"] == 3
    assert plist_path.is_file()
    parsed = plistlib.loads(plist_path.read_bytes())
    assert parsed["Label"] == "com.notebookbridge.watch"
    assert parsed["StartInterval"] == 86400
    tmp_files = list(plist_path.parent.glob("*.tmp"))
    assert tmp_files == []


# --- Scenario 2: playwright_gateway._atomic_write_bytes ---


@given("a destination path for playwright_gateway _atomic_write_bytes")
def given_pw_dest(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["pw_dest"] = tmp_path / "audio.mp3"
    ctx["pw_bytes"] = b"ID3-audio-payload"


@when("playwright _atomic_write_bytes encounters two transient PermissionError failures")
def when_pw_write_flaky(ctx: dict[str, Any]) -> None:
    flaky, attempts = _make_flaky_replace(2)
    ctx["attempts"] = attempts
    with (
        patch.object(Path, "replace", flaky),
        patch("notebookbridge.adapters.atomic_json_state.threading.Event.wait"),
    ):
        pw_atomic_write_bytes(ctx["pw_dest"], ctx["pw_bytes"])


@then("the destination file contains the expected bytes with zero stray temp files")
def then_pw_written(ctx: dict[str, Any]) -> None:
    dest: Path = ctx["pw_dest"]
    assert ctx["attempts"]["count"] == 3
    assert dest.read_bytes() == ctx["pw_bytes"]
    assert list(dest.parent.glob("*.tmp.*")) == []


# --- Scenario 3: SourceLibraryService atomic writes ---


@given("target paths for SourceLibraryService atomic text and byte writes")
def given_lib_paths(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["text_target"] = tmp_path / "note.md"
    ctx["byte_target"] = tmp_path / "blob.bin"


@when("both atomic writes encounter two transient PermissionError failures")
def when_lib_writes_flaky(ctx: dict[str, Any]) -> None:
    flaky_t, attempts_t = _make_flaky_replace(2)
    flaky_b, attempts_b = _make_flaky_replace(2)
    ctx["attempts_t"] = attempts_t
    ctx["attempts_b"] = attempts_b
    with (
        patch.object(Path, "replace", flaky_t),
        patch("notebookbridge.adapters.atomic_json_state.threading.Event.wait"),
    ):
        SourceLibraryService.write_text_file_atomic(ctx["text_target"], "hello world")
    with (
        patch.object(Path, "replace", flaky_b),
        patch("notebookbridge.adapters.atomic_json_state.threading.Event.wait"),
    ):
        SourceLibraryService._write_bytes_file_atomic(  # noqa: SLF001
            ctx["byte_target"], b"\x01\x02\x03"
        )


@then("both target files contain the expected content with zero stray temp files")
def then_lib_written(ctx: dict[str, Any]) -> None:
    assert ctx["attempts_t"]["count"] == 3
    assert ctx["attempts_b"]["count"] == 3
    assert ctx["text_target"].read_text(encoding="utf-8") == "hello world"
    assert ctx["byte_target"].read_bytes() == b"\x01\x02\x03"
    assert list(ctx["text_target"].parent.glob("*.tmp")) == []


# --- Scenario 4: trailing horizontal whitespace on opening fence ---


@given("markdown documents with spaces or tabs after the opening frontmatter fence")
def given_ws_fence_docs(ctx: dict[str, Any]) -> None:
    ctx["space_doc"] = "---   \ntitle: SpaceFence\n---\nSpace body\n"
    ctx["tab_crlf_doc"] = "---\t \r\ntitle: TabFence\r\n---\r\nTab body\r\n"


@when("SourceLibraryService.split_frontmatter parses each whitespace-fence document")
def when_split_ws_fence(ctx: dict[str, Any]) -> None:
    ctx["space_res"] = SourceLibraryService.split_frontmatter(ctx["space_doc"])
    ctx["tab_res"] = SourceLibraryService.split_frontmatter(ctx["tab_crlf_doc"])


@then("the frontmatter dict and body text are parsed accurately")
def then_ws_fence_parsed(ctx: dict[str, Any]) -> None:
    assert ctx["space_res"] == ({"title": "SpaceFence"}, "Space body\n")
    assert ctx["tab_res"] == ({"title": "TabFence"}, "Tab body\r\n")


# --- Scenario 5: horizontal rules wrapping plain text ---


@given("a markdown document with plain text between two horizontal rules")
def given_hr_plain_text(ctx: dict[str, Any]) -> None:
    ctx["hr_doc"] = "---\nFirst paragraph between rules.\n---\nSecond paragraph.\n"


@when("SourceLibraryService.split_frontmatter parses the horizontal rule document")
def when_split_hr_doc(ctx: dict[str, Any]) -> None:
    ctx["hr_res"] = SourceLibraryService.split_frontmatter(ctx["hr_doc"])


@then("an empty dict and the full original raw text are returned")
def then_hr_preserved(ctx: dict[str, Any]) -> None:
    assert ctx["hr_res"] == ({}, ctx["hr_doc"])


# --- Scenario 6: resolve_blob_document non-dict meta JSON ---


@given("a workspace containing CAS blobs with array JSON and null metadata sidecars")
def given_malformed_blobs(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["ws"] = tmp_path / "ws"
    blobs_dir = ctx["ws"] / ".library" / "blobs"
    blobs_dir.mkdir(parents=True)
    sha_array = "a" * 64
    sha_null = "b" * 64
    (blobs_dir / sha_array).write_text("array blob body", encoding="utf-8")
    (blobs_dir / f"{sha_array}.meta.json").write_text("[]", encoding="utf-8")
    (blobs_dir / sha_null).write_text("null meta body", encoding="utf-8")
    (blobs_dir / f"{sha_null}.meta.json").write_text(
        json.dumps({"title": "Recovered", "metadata": None}),
        encoding="utf-8",
    )
    ctx["sha_array"] = sha_array
    ctx["sha_null"] = sha_null
    ctx["svc"] = SourceLibraryService()


@when("SourceLibraryService.resolve_blob_document loads both blobs")
def when_load_malformed_blobs(ctx: dict[str, Any]) -> None:
    ctx["doc_array"] = ctx["svc"].resolve_blob_document(ctx["sha_array"], ctx["ws"])
    ctx["doc_null"] = ctx["svc"].resolve_blob_document(ctx["sha_null"], ctx["ws"])


@then("the array sidecar returns None and the null metadata sidecar returns a document")
def then_malformed_blobs_safe(ctx: dict[str, Any]) -> None:
    assert ctx["doc_array"] is None
    assert ctx["doc_null"] is not None
    assert ctx["doc_null"].title == "Recovered"
    assert ctx["doc_null"].content == "null meta body"


# --- Scenario 7: TrayScheduler rejects inf ---


@given("a positive infinity interval value")
def given_inf_interval(ctx: dict[str, Any]) -> None:
    ctx["interval"] = float("inf")


@when("a TrayScheduler is initialized with that interval")
def when_init_tray_scheduler(ctx: dict[str, Any]) -> None:
    try:
        TrayScheduler(interval_seconds=ctx["interval"])
        ctx["error"] = None
    except ValueError as exc:
        ctx["error"] = exc


@then("ValueError is raised")
def then_value_error_raised(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValueError)
