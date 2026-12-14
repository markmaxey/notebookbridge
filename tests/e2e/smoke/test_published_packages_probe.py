"""Opt-in E2E smoke test probing published GitHub release assets and container images."""

from __future__ import annotations

import os
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenario, then, when
from scripts.verify_published_packages import verify_published_assets

import notebookbridge

FEATURE_FILE = "../../features/82b_smoke_fixtures_and_package_probes.feature"


def _resolve_release_tag() -> str:
    return os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"


def run_published_packages_probe_mock_mode(
    repo: str = "markmaxey/notebookbridge",
) -> dict[str, Any]:
    """Execute and assert published packages verification probe in mock mode."""
    release_tag = _resolve_release_tag()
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


def run_published_packages_probe_live(repo: str = "markmaxey/notebookbridge") -> dict[str, Any]:
    """Execute and assert opt-in live probe verifying published GitHub release assets."""
    if not os.getenv("NOTEBOOKLM_CHECK_PUBLISHED") and not os.getenv("NOTEBOOKLM_LIVE_SMOKE"):
        pytest.skip(
            "Opt-in live published package probe skipped. Set NOTEBOOKLM_CHECK_PUBLISHED=true."
        )

    release_tag = _resolve_release_tag()
    res = verify_published_assets(
        repo=repo,
        tag=release_tag,
        mock_mode=False,
    )
    assert res["status"] == "ok", f"Release metadata query failed: {res.get('error')}"
    assert len(res["assets"]) > 0, f"No assets found in release {release_tag}"
    return res


@pytest.fixture
def probe_context() -> dict[str, Any]:
    return {}


@pytest.mark.smoke
@scenario(
    FEATURE_FILE,
    "Published package probe succeeds in mock mode for the resolved release tag",
)
def test_published_packages_probe_mock_mode() -> None:
    """Verify published packages verification probe works in mock mode."""


@pytest.mark.live_smoke
@scenario(
    FEATURE_FILE,
    "Published package live probe verifies GitHub release assets when opted in",
)
def test_published_packages_probe_live() -> None:
    """Opt-in live probe verifying published release assets on GitHub Releases."""


@given(parsers.parse('the published package verification probe targeting repository "{repo}"'))
def given_probe_repo(probe_context: dict[str, Any], repo: str) -> None:
    probe_context["repo"] = repo
    probe_context["release_tag"] = _resolve_release_tag()


@when("executing verify_published_assets in mock mode for the resolved release tag")
def when_executing_mock_probe(probe_context: dict[str, Any]) -> None:
    probe_context["result"] = verify_published_assets(
        repo=probe_context["repo"],
        tag=probe_context["release_tag"],
        mock_mode=True,
    )


@then('the probe should report status "ok" with matching tag and at least 4 available assets')
def then_verify_mock_probe_result(probe_context: dict[str, Any]) -> None:
    res = probe_context["result"]
    release_tag = probe_context["release_tag"]
    assert res["status"] == "ok"
    assert res["tag"] == release_tag
    assert len(res["assets"]) >= 4
    for asset in res["assets"]:
        assert asset["available"] is True


@given(parsers.parse('an opt-in live published package probe environment for repository "{repo}"'))
def given_opt_in_live_probe(probe_context: dict[str, Any], repo: str) -> None:
    if not os.getenv("NOTEBOOKLM_CHECK_PUBLISHED") and not os.getenv("NOTEBOOKLM_LIVE_SMOKE"):
        pytest.skip(
            "Opt-in live published package probe skipped. Set NOTEBOOKLM_CHECK_PUBLISHED=true."
        )
    probe_context["repo"] = repo
    probe_context["release_tag"] = _resolve_release_tag()


@when("querying published GitHub release assets for the resolved release tag")
def when_executing_live_probe(probe_context: dict[str, Any]) -> None:
    probe_context["result"] = verify_published_assets(
        repo=probe_context["repo"],
        tag=probe_context["release_tag"],
        mock_mode=False,
    )


@then('the live probe should report status "ok" and find at least one published asset')
def then_verify_live_probe_result(probe_context: dict[str, Any]) -> None:
    res = probe_context["result"]
    release_tag = probe_context["release_tag"]
    assert res["status"] == "ok", f"Release metadata query failed: {res.get('error')}"
    assert len(res["assets"]) > 0, f"No assets found in release {release_tag}"
