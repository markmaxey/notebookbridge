"""BDD step definitions for Story 30.4.1 (TD-001, TD-002, TD-003, TD-021)."""

import io
import threading
import time
from pathlib import Path
from typing import Any

import docx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.tray_scheduler import TrayScheduler
from notebookbridge.extractors import parsers as parsers_mod
from notebookbridge.extractors.parsers import (
    DocxParser,
    HTMLParserStrategy,
)
from notebookbridge.gui.wizard import SetupWizardController

try:
    from notebookbridge.extractors.parsers import DOCXParserStrategy
except ImportError:
    DOCXParserStrategy = DocxParser

FEATURE_FILE = "../../features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature"


@scenario(
    FEATURE_FILE,
    "HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty",
)
def test_html_parser_fallback_on_empty_markdown() -> None:
    """Scenario: HTMLParserStrategy falls back to BeautifulSoup plain text."""


@scenario(
    FEATURE_FILE,
    "DOCX body paragraphs preceding headings do not populate first_heading metadata",
)
def test_docx_body_paragraph_preceding_heading() -> None:
    """Scenario: DOCX body paragraphs preceding headings do not populate first_heading metadata."""


@scenario(
    FEATURE_FILE,
    "Zero-PII wizard config generation explicitly scrubs secondary_email",
)
def test_zero_pii_wizard_scrubs_secondary_email() -> None:
    """Scenario: Zero-PII wizard config generation explicitly scrubs secondary_email."""


@scenario(
    FEATURE_FILE,
    "TrayScheduler waits on condition Event with pause awareness instead of polling sleep",
)
def test_tray_scheduler_condition_event_wait() -> None:
    """Scenario: TrayScheduler waits on condition Event instead of polling sleep."""


# --- Scenario 1: HTMLParserStrategy fallback ---


@given(
    "a short HTML snippet whose boilerplate cleaning returns an empty string",
    target_fixture="context",
)
def given_short_html_snippet(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    raw_html = "<html><body><p>Short fallback snippet</p></body></html>"
    monkeypatch.setattr(parsers_mod, "clean_html_to_markdown", lambda *_, **__: "")
    return {"raw_html": raw_html, "doc": None}


@when("HTMLParserStrategy parses the snippet")
def when_html_parser_parses_snippet(context: dict[str, Any]) -> None:
    parser = HTMLParserStrategy()
    context["doc"] = parser.parse(context["raw_html"])


@then("it returns a non-empty SourceDocument containing the BeautifulSoup extracted plain text")
def then_returns_extracted_plain_text(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert doc.content.strip() != "", "Expected doc.content to be non-empty"
    assert "Short fallback snippet" in doc.content


# --- Scenario 2: DOCX body paragraphs preceding headings ---


@given(
    "a DOCX document that starts with a normal body paragraph followed by a Heading 1",
    target_fixture="context",
)
def given_docx_with_body_before_heading() -> dict[str, Any]:
    doc = docx.Document()
    doc.add_paragraph("Intro body paragraph")
    doc.add_heading("Actual Document Heading", level=1)
    buf = io.BytesIO()
    doc.save(buf)
    return {"source": buf.getvalue(), "doc": None}


@when("DOCXParserStrategy parses the document")
def when_docx_parser_parses(context: dict[str, Any]) -> None:
    parser = DOCXParserStrategy()
    context["doc"] = parser.parse(context["source"])


@then("first_heading metadata resolves to the Heading 1 text rather than the body paragraph")
def then_first_heading_resolves_to_heading_1(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert doc.title == "Actual Document Heading", (
        f"Expected title 'Actual Document Heading', got {doc.title!r}"
    )


# --- Scenario 3: Zero-PII wizard scrubs secondary_email ---


@given(
    "a SetupWizardController with a populated secondary_email address",
    target_fixture="context",
)
def given_wizard_with_secondary_email(tmp_path: Path) -> dict[str, Any]:
    controller = SetupWizardController()
    controller.secondary_email = "leak@personal.org"
    return {"controller": controller, "tmp_path": tmp_path, "config": None}


@when("generate_zero_pii_config is called")
def when_generate_zero_pii_config(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    context["config"] = controller.generate_zero_pii_config(context["tmp_path"])


@then("secondary_email is scrubbed to empty and omitted from the exported profile")
def then_secondary_email_is_scrubbed(context: dict[str, Any]) -> None:
    controller: SetupWizardController = context["controller"]
    config = context["config"]
    assert controller.secondary_email == "", (
        f"Expected controller.secondary_email == '', got {controller.secondary_email!r}"
    )
    assert config is not None
    assert config.profile.secondary_email is None, (
        f"Expected config.profile.secondary_email is None, got {config.profile.secondary_email!r}"
    )


# --- Scenario 4: TrayScheduler Event-Wait ---


@given(
    "a TrayScheduler running with a configured interval",
    target_fixture="context",
)
def given_tray_scheduler_with_interval() -> dict[str, Any]:
    executed = threading.Event()

    def cb() -> None:
        executed.set()

    scheduler = TrayScheduler(interval_seconds=30.0, sync_callback=cb)
    return {
        "scheduler": scheduler,
        "executed": executed,
        "sleep_calls": [],
        "pause_duration": None,
        "resume_duration": None,
        "stop_duration": None,
    }


@when("the scheduler waits between cycles, pauses, and stops")
def when_scheduler_waits_pauses_stops(
    context: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    scheduler: TrayScheduler = context["scheduler"]
    executed: threading.Event = context["executed"]
    sleep_calls = context["sleep_calls"]

    orig_sleep = time.sleep

    def tracked_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)
        orig_sleep(seconds)

    monkeypatch.setattr(time, "sleep", tracked_sleep)

    scheduler.start()
    assert executed.wait(timeout=2.0), "Initial callback did not execute"

    t0 = time.monotonic()
    scheduler.pause()
    context["pause_duration"] = time.monotonic() - t0

    t1 = time.monotonic()
    scheduler.resume()
    context["resume_duration"] = time.monotonic() - t1

    t2 = time.monotonic()
    scheduler.stop()
    context["stop_duration"] = time.monotonic() - t2


@then("it blocks on Event.wait without tight polling sleeps and shuts down immediately on stop")
def then_blocks_on_event_wait(context: dict[str, Any]) -> None:
    scheduler: TrayScheduler = context["scheduler"]
    sleep_calls = context["sleep_calls"]

    assert hasattr(scheduler, "_wake_event"), "TrayScheduler must have _wake_event attribute"
    assert isinstance(scheduler._wake_event, threading.Event)  # noqa: SLF001

    assert len(sleep_calls) == 0, (
        f"Expected 0 time.sleep calls, but got {len(sleep_calls)}: {sleep_calls[:5]}"
    )

    pause_dur = context["pause_duration"]
    resume_dur = context["resume_duration"]
    stop_dur = context["stop_duration"]
    assert pause_dur is not None
    assert pause_dur < 0.2, f"pause took {pause_dur:.3f}s (>= 0.2s)"
    assert resume_dur is not None
    assert resume_dur < 0.2, f"resume took {resume_dur:.3f}s (>= 0.2s)"
    assert stop_dur is not None
    assert stop_dur < 0.2, f"stop took {stop_dur:.3f}s (>= 0.2s)"
