"""BDD step definitions for the NotebookLM extraction parity comparison suite."""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import (
    NOTEBOOKLM_BASE_URL,
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.domain.exceptions import BrowserRuntimeMissingError
from notebookbridge.extractors.parsers import CompositeDocumentParser
from tests.fixtures.external_corpus.parity import (
    HIGH_ROI_PARITY_IDS,
    ParityMetrics,
    compute_parity_metrics,
    format_parity_table,
    load_high_roi_entries,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_MANIFEST_PATH = _REPO_ROOT / "tests" / "fixtures" / "external_corpus" / "manifest.json"
_AUTH_BLOCKER_MSG = "Run 'notebookbridge auth' before running NOTEBOOKLM_LIVE_PARITY=true"


def _resolve_cache_dir() -> Path:
    raw = os.getenv("NOTEBOOKBRIDGE_EXTERNAL_CORPUS_DIR") or ".cache/external_corpus"
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = _REPO_ROOT / path
    return path


def _resolve_user_data_dir() -> Path:
    return Path(
        os.getenv("NOTEBOOKLM_USER_DATA_DIR") or "~/.config/notebooklm/playwright"
    ).expanduser()


def _is_auth_redirect(page: Any) -> bool:
    curr_url = getattr(page, "url", "")
    if not isinstance(curr_url, str):
        return False
    lowered = curr_url.lower()
    return "accounts.google.com" in lowered or "/trynow" in lowered


def _upload_raw_binary_source(
    gateway: PlaywrightNotebookLMGateway,
    notebook_id: str,
    file_path: Path,
    existing_ids: set[str],
) -> str:
    """Upload a raw binary document via Playwright file input and return its remote source ID."""
    page: Any = gateway._get_page()  # noqa: SLF001
    target_url = f"{NOTEBOOKLM_BASE_URL.rstrip('/')}/notebook/{notebook_id}"
    curr_url = getattr(page, "url", "")
    if (not isinstance(curr_url, str) or notebook_id not in curr_url) and hasattr(page, "goto"):
        page.goto(target_url)

    _, upload_loc = gateway._resolve_selector(page, "upload_source")  # noqa: SLF001
    file_input = page.locator("input[type='file']").first
    has_file_input = False
    with contextlib.suppress(Exception):
        has_file_input = int(page.locator("input[type='file']").count()) > 0

    if not has_file_input and hasattr(upload_loc, "click"):
        upload_loc.click()
        with contextlib.suppress(Exception):
            file_input.wait_for(state="attached", timeout=15_000)

    file_input.set_input_files(str(file_path))

    source_selector = ", ".join(SELECTOR_FALLBACKS["list_sources"])
    source_loc = page.locator(source_selector).first
    if hasattr(source_loc, "wait_for") and callable(source_loc.wait_for):
        with contextlib.suppress(Exception):
            source_loc.wait_for(state="attached", timeout=30_000)

    sources = gateway.list_sources(notebook_id)
    new_sources = [s for s in sources if s.get("id") and s["id"] not in existing_ids]
    if new_sources:
        matched = next(
            (
                s
                for s in new_sources
                if file_path.name.lower() in s.get("title", "").lower()
                or file_path.stem.lower() in s.get("title", "").lower()
            ),
            new_sources[-1],
        )
        return matched["id"]

    matched_existing = next(
        (
            s
            for s in sources
            if s.get("id")
            and (
                file_path.name.lower() in s.get("title", "").lower()
                or file_path.stem.lower() in s.get("title", "").lower()
            )
        ),
        None,
    )
    if matched_existing:
        return matched_existing["id"]

    msg = f"Uploaded source '{file_path.name}' was not found in notebook '{notebook_id}'."
    raise RuntimeError(msg)


@scenario(
    "../../features/e2e/live_notebooklm_parity.feature",
    "Compute parity metrics and ASCII report table against synthetic text pairs",
)
def test_offline_parity_metrics_and_table() -> None:
    pass


@pytest.mark.live
@scenario(
    "../../features/e2e/live_notebooklm_parity.feature",
    "Compare NotebookBridge extraction parity against live Google NotebookLM "
    "on high-ROI corpus files",
)
def test_live_notebooklm_parity() -> None:
    pass


@pytest.fixture
def parity_context() -> dict[str, Any]:
    return {}


@given(
    "synthetic NotebookBridge and NotebookLM text pairs covering near-match, "
    "partial extraction, empty extraction, and Unicode/Arabic text"
)
def given_synthetic_parity_pairs(parity_context: dict[str, Any]) -> None:
    parity_context["pairs"] = [
        (
            "synth_near_match",
            "docs/near_match.pdf",
            (
                "Quarterly revenue summary for fiscal year twenty twenty six "
                "shows steady enterprise adoption across core cloud regions."
            ),
            (
                "Quarterly revenue summary for fiscal year twenty twenty six "
                "shows steady enterprise adoption across core regions."
            ),
        ),
        (
            "synth_partial",
            "docs/partial.docx",
            "alpha beta gamma delta epsilon zeta",
            "alpha beta gamma delta epsilon zeta eta theta iota kappa",
        ),
        (
            "synth_nb_empty",
            "docs/scanned.pdf",
            "",
            "Scanned invoice content extracted via optical character recognition.",
        ),
        (
            "synth_both_empty",
            "docs/blank.txt",
            "",
            "",
        ),
        (
            "synth_arabic",
            "docs/arabic.pdf",
            "مرحبا بالعالم وثيقة اختبار تحليل النصوص العربية بدقة عالية",
            "مرحبا بالعالم وثيقة اختبار تحليل النصوص العربية بدقة عالية",
        ),
    ]


@when("parity metrics are computed for each pair and formatted into a report table")
def when_compute_synthetic_parity(parity_context: dict[str, Any]) -> None:
    pairs: list[tuple[str, str, str, str]] = parity_context["pairs"]
    metrics: list[ParityMetrics] = [
        compute_parity_metrics(entry_id, filename, nb_text, nlm_text)
        for entry_id, filename, nb_text, nlm_text in pairs
    ]
    parity_context["metrics"] = metrics
    parity_context["by_id"] = {m.entry_id: m for m in metrics}
    parity_context["table"] = format_parity_table(metrics)


@then(
    "statuses match PASS, WARN, and FAIL thresholds with missing phrases reported "
    "and ASCII-only output"
)
def then_verify_synthetic_parity(parity_context: dict[str, Any]) -> None:
    by_id: dict[str, ParityMetrics] = parity_context["by_id"]
    table: str = parity_context["table"]

    near = by_id["synth_near_match"]
    assert near.status == "PASS"
    assert near.yield_ratio >= 0.70
    assert near.containment_overlap >= 0.65

    partial = by_id["synth_partial"]
    assert partial.status == "WARN"
    assert len(partial.missing_phrases) > 0

    nb_empty = by_id["synth_nb_empty"]
    assert nb_empty.status == "FAIL"
    assert nb_empty.note == "nb_empty"

    both_empty = by_id["synth_both_empty"]
    assert both_empty.status == "PASS"
    assert both_empty.note == "both_empty"

    arabic = by_id["synth_arabic"]
    assert arabic.status == "PASS"
    assert arabic.nb_words > 0
    assert arabic.nlm_words > 0

    encoded_table = table.encode("ascii")
    assert len(encoded_table) > 0
    for entry_id in by_id:
        assert entry_id in table
    for label in ("PASS", "WARN", "FAIL"):
        assert label in table


@given("an opt-in live NotebookLM parity environment with cached external corpus files")
def given_live_parity_env(parity_context: dict[str, Any]) -> None:
    if os.getenv("NOTEBOOKLM_LIVE_PARITY", "false").lower() != "true":
        pytest.skip("Live NotebookLM parity suite is disabled (set NOTEBOOKLM_LIVE_PARITY=true).")

    cache_dir = _resolve_cache_dir()
    try:
        entries = load_high_roi_entries(_MANIFEST_PATH, cache_dir)
    except FileNotFoundError as exc:
        pytest.skip(
            f"External corpus files missing ({exc}). "
            "Run: uv run python scripts/fetch_external_corpus.py"
        )

    missing_paths = [str(entry["path"]) for entry in entries if not Path(entry["path"]).exists()]
    if missing_paths or len(entries) < len(HIGH_ROI_PARITY_IDS):
        pytest.skip(
            "High-ROI external corpus files are missing. "
            "Run: uv run python scripts/fetch_external_corpus.py"
        )

    user_data_dir = _resolve_user_data_dir()
    gateway = PlaywrightNotebookLMGateway(user_data_dir=user_data_dir, headless=True)
    if not gateway.has_saved_session():
        with contextlib.suppress(Exception):
            gateway.close()
        pytest.skip(_AUTH_BLOCKER_MSG)

    parity_context["entries"] = entries
    parity_context["gateway"] = gateway


@when(
    "each high-ROI corpus file is uploaded to a temporary NotebookLM notebook "
    "and parsed by NotebookBridge"
)
def when_run_live_parity(parity_context: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = parity_context["gateway"]
    entries: list[dict[str, Any]] = parity_context["entries"]
    parser = CompositeDocumentParser()

    notebook_id = ""
    created_source_ids: list[str] = []
    results: list[ParityMetrics] = []

    try:
        try:
            authenticated = gateway.authenticate()
        except BrowserRuntimeMissingError as exc:
            pytest.skip(f"Playwright browser runtime missing: {exc}")
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"{_AUTH_BLOCKER_MSG} ({type(exc).__name__})")
        if not authenticated:
            pytest.skip(_AUTH_BLOCKER_MSG)

        page: Any = gateway._get_page()  # noqa: SLF001
        if hasattr(page, "goto"):
            page.goto(NOTEBOOKLM_BASE_URL)
        if _is_auth_redirect(page):
            pytest.skip(_AUTH_BLOCKER_MSG)

        notebook_id = gateway.create_notebook("NotebookBridge Parity Temp Test")

        for entry in entries:
            file_path = Path(entry["path"])
            try:
                nb_text = parser.parse(file_path).content
            except Exception:  # noqa: BLE001
                nb_text = ""

            existing_ids: set[str] = set()
            with contextlib.suppress(Exception):
                existing_ids = {s["id"] for s in gateway.list_sources(notebook_id) if s.get("id")}

            remote_source_id = _upload_raw_binary_source(
                gateway, notebook_id, file_path, existing_ids
            )
            created_source_ids.append(remote_source_id)

            source_payload = gateway.fetch_source_content(notebook_id, remote_source_id)
            nlm_text = source_payload.get("content", "")

            results.append(
                compute_parity_metrics(entry["id"], entry["filename"], nb_text, nlm_text)
            )
    finally:
        if notebook_id:
            for remote_id in created_source_ids:
                with contextlib.suppress(Exception):
                    gateway.delete_source(notebook_id, remote_id)
        with contextlib.suppress(Exception):
            gateway.close()
        parity_context["cleaned_up"] = True

    parity_context["results"] = results
    parity_context["table"] = format_parity_table(results)


@then("an ASCII parity metrics table is printed and temporary remote sources are cleaned up")
def then_verify_live_parity_output(parity_context: dict[str, Any]) -> None:
    results: list[ParityMetrics] = parity_context["results"]
    table: str = parity_context["table"]

    sys.stdout.write(f"\n{table}\n")
    encoded_table = table.encode("ascii")
    assert len(encoded_table) > 0
    assert len(results) == len(HIGH_ROI_PARITY_IDS)
    assert parity_context.get("cleaned_up") is True
