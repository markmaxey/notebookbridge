"""Shared offline/live smoke probe helpers without test_* cross-imports."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest
from scripts.verify_published_packages import verify_published_assets

import notebookbridge
from notebookbridge.adapters.playwright_gateway import PlaywrightNotebookLMGateway
from notebookbridge.adapters.target_provider import NotebookLMTargetProvider
from notebookbridge.domain.models import ContextMetadata, SourceDocument

_COOKIE_CANDIDATES = (
    "storage_state.json",
    "cookies.json",
    "Default/Cookies",
    "Default/Network/Cookies",
)


def resolve_release_tag() -> str:
    return os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"


def run_published_packages_probe_mock_mode(
    repo: str = "markmaxey/notebookbridge",
) -> dict[str, Any]:
    """Execute and assert published packages verification probe in mock mode."""
    release_tag = resolve_release_tag()
    res = verify_published_assets(
        repo=repo,
        tag=release_tag,
        mock_mode=True,
    )
    assert res["status"] == "ok"
    assert res["tag"] == release_tag
    assert len(res["assets"]) >= 4
    for asset in res["assets"]:
        assert asset["available"] is True
    return res


def run_published_packages_probe_live(
    repo: str = "markmaxey/notebookbridge",
) -> dict[str, Any]:
    """Execute and assert opt-in live probe verifying published GitHub release assets."""
    if not os.getenv("NOTEBOOKLM_CHECK_PUBLISHED") and not os.getenv("NOTEBOOKLM_LIVE_SMOKE"):
        pytest.skip(
            "Opt-in live published package probe skipped. Set NOTEBOOKLM_CHECK_PUBLISHED=true."
        )

    release_tag = resolve_release_tag()
    res = verify_published_assets(
        repo=repo,
        tag=release_tag,
        mock_mode=False,
    )
    assert res["status"] == "ok", f"Release metadata query failed: {res.get('error')}"
    assert len(res["assets"]) > 0, f"No assets found in release {release_tag}"
    return res


def resolve_user_data_dir() -> Path:
    return Path(
        os.getenv("NOTEBOOKLM_USER_DATA_DIR") or "~/.config/notebooklm/playwright"
    ).expanduser()


def has_saved_session(gateway: PlaywrightNotebookLMGateway, user_data_dir: Path) -> bool:
    has_session_fn = getattr(gateway, "has_saved_session", None)
    if callable(has_session_fn):
        return bool(has_session_fn())
    resolved_dir = user_data_dir.expanduser()
    return any(
        (resolved_dir / rel_path).exists() and (resolved_dir / rel_path).stat().st_size > 0
        for rel_path in _COOKIE_CANDIDATES
    )


def close_gateway(gateway: PlaywrightNotebookLMGateway) -> None:
    close_fn = getattr(gateway, "close", None)
    if callable(close_fn):
        close_fn()


def ensure_live_smoke_enabled(live_context: dict[str, Any]) -> None:
    live_smoke_enabled = os.getenv("NOTEBOOKLM_LIVE_SMOKE", "false").lower() == "true"
    if not live_smoke_enabled:
        pytest.skip("Live smoke test environment not enabled (set NOTEBOOKLM_LIVE_SMOKE=true)")
    live_context["enabled"] = True


def ensure_live_multi_source_enabled(live_context: dict[str, Any]) -> None:
    live_smoke_enabled = os.getenv("NOTEBOOKLM_LIVE_SMOKE", "false").lower() == "true"
    multi_source_enabled = os.getenv("NOTEBOOKLM_LIVE_MULTI_SOURCE", "false").lower() == "true"
    if not (live_smoke_enabled and multi_source_enabled):
        pytest.skip(
            "Live multi-source smoke test environment not enabled "
            "(set NOTEBOOKLM_LIVE_SMOKE=true and NOTEBOOKLM_LIVE_MULTI_SOURCE=true)"
        )
    live_context["enabled"] = True
    live_context["multi_source"] = True


def run_single_canary_probe(
    live_context: dict[str, Any],
    fixtures_dir: Path,
    gateway: PlaywrightNotebookLMGateway | None = None,
    user_data_dir: Path | None = None,
) -> None:
    canary_file = fixtures_dir / "canary.txt"
    assert canary_file.exists()
    canary_doc = SourceDocument(
        id="doc_canary_001",
        title="Live Canary Document",
        content=canary_file.read_text(encoding="utf-8"),
    )

    resolved_dir = user_data_dir or resolve_user_data_dir()
    gw = gateway or PlaywrightNotebookLMGateway(user_data_dir=resolved_dir, headless=True)
    provider = NotebookLMTargetProvider(gw)

    notebook_id = "nb_canary_temp_123"
    remote_source_id = None
    try:
        if not has_saved_session(gw, resolved_dir):
            pytest.fail(
                f"NotebookLM live session is not authenticated at {resolved_dir}. "
                "Run 'notebookbridge auth' before running --live probes."
            )
        gw.authenticate()
        notebook_id = provider.ensure_notebook_exists("Canary Smoke Test Notebook")
        remote_source_id = provider.upload_document(notebook_id, canary_doc)
        live_context["uploaded_notebook_id"] = notebook_id
        live_context["remote_source_id"] = remote_source_id
    finally:
        try:
            if remote_source_id and notebook_id:
                gw.delete_source(notebook_id, remote_source_id)
        finally:
            close_gateway(gw)


def run_multi_source_canary_probe(
    live_context: dict[str, Any],
    fixtures_dir: Path,
    gateway: PlaywrightNotebookLMGateway | None = None,
    user_data_dir: Path | None = None,
) -> None:
    pdf_fixture = fixtures_dir / "invalid.pdf"
    html_fixture = fixtures_dir / "sample_page.html"
    txt_fixture = fixtures_dir / "canary.txt"

    pdf_content = (
        pdf_fixture.read_text(encoding="utf-8", errors="ignore")
        if pdf_fixture.exists()
        else "%PDF-1.4 canary probe"
    )
    html_content = (
        html_fixture.read_text(encoding="utf-8")
        if html_fixture.exists()
        else "<html><body>Canary Probe</body></html>"
    )
    txt_content = (
        txt_fixture.read_text(encoding="utf-8")
        if txt_fixture.exists()
        else "Canary Probe Text Document"
    )

    docs = [
        SourceDocument(
            id="doc_ms_pdf_001",
            title="Canary Multi Spec.pdf",
            content=pdf_content,
            metadata=ContextMetadata(
                filename="canary_spec.pdf",
                file_format="pdf",
                content_type="application/pdf",
                source_url="https://example.com/canary_spec.pdf",
                title="Canary Multi Spec.pdf",
                author="CanaryTester",
            ),
        ),
        SourceDocument(
            id="doc_ms_html_002",
            title="Canary Multi Page.html",
            content=html_content,
            metadata=ContextMetadata(
                filename="canary_page.html",
                file_format="html",
                content_type="text/html",
                source_url="https://example.com/canary_page.html",
                title="Canary Multi Page.html",
                author="CanaryTester",
            ),
        ),
        SourceDocument(
            id="doc_ms_txt_003",
            title="Canary Multi Notes.txt",
            content=txt_content,
            metadata=ContextMetadata(
                filename="canary_notes.txt",
                file_format="txt",
                content_type="text/plain",
                source_url="https://example.com/canary_notes.txt",
                title="Canary Multi Notes.txt",
                author="CanaryTester",
            ),
        ),
    ]

    resolved_dir = user_data_dir or resolve_user_data_dir()
    gw = gateway or PlaywrightNotebookLMGateway(user_data_dir=resolved_dir, headless=True)
    provider = NotebookLMTargetProvider(gw)

    notebook_id = "nb_canary_multi_source_456"
    uploaded_sources: list[dict[str, Any]] = []
    try:
        if not has_saved_session(gw, resolved_dir):
            pytest.fail(
                f"NotebookLM live session is not authenticated at {resolved_dir}. "
                "Run 'notebookbridge auth' before running --live probes."
            )
        gw.authenticate()
        notebook_id = provider.ensure_notebook_exists("Multi-Source Live Canary Probe Notebook")
        for doc in docs:
            remote_src_id = provider.upload_document(notebook_id, doc)
            uploaded_sources.append({"remote_id": remote_src_id, "doc": doc})
        live_context["uploaded_notebook_id"] = notebook_id
        live_context["uploaded_sources"] = uploaded_sources
    finally:
        try:
            for item in uploaded_sources:
                remote_id = item.get("remote_id")
                if notebook_id and remote_id:
                    gw.delete_source(notebook_id, remote_id)
        finally:
            close_gateway(gw)
            live_context["teardown_executed"] = True
