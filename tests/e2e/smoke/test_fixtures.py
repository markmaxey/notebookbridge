"""BDD step definitions for local HTTP smoke fixture server verification."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/82b_smoke_fixtures_and_package_probes.feature"


@pytest.fixture
def fixture_context() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Local HTTP fixture server exposes expected deterministic smoke test files",
)
def test_local_http_server_and_fixtures() -> None:
    """Scenario: Verify local HTTP server URL and required smoke fixture files."""


@given("a running local HTTP fixture server and fixtures directory")
def given_local_http_server_and_fixtures(
    fixture_context: dict[str, Any],
    local_http_server: str,
    fixtures_dir: Path,
) -> None:
    fixture_context["server_url"] = local_http_server
    fixture_context["fixtures_dir"] = fixtures_dir


@when("verifying required smoke fixture assets on disk and server URL")
def when_verifying_smoke_fixtures(fixture_context: dict[str, Any]) -> None:
    fixtures_dir: Path = fixture_context["fixtures_dir"]
    required_files = [
        "canary.txt",
        "invalid.pdf",
        "sample_doc.txt",
        "sample_page.html",
        "sample_bookmark.html",
        "empty.txt",
    ]
    fixture_context["existing"] = {name: (fixtures_dir / name).exists() for name in required_files}


@then("all smoke fixture files should exist and the server URL should use HTTP")
def then_verify_smoke_fixtures(fixture_context: dict[str, Any]) -> None:
    for name, exists in fixture_context["existing"].items():
        assert exists, f"Missing smoke fixture: {name}"
    assert fixture_context["server_url"].startswith("http://")
