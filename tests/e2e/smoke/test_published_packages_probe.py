"""Opt-in E2E smoke test probing published GitHub release assets and container images."""

import os

import pytest
from scripts.verify_published_packages import verify_published_assets

import notebookbridge


def _resolve_release_tag() -> str:
    return os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"


@pytest.mark.smoke
def test_published_packages_probe_mock_mode():
    """Verify published packages verification probe works in mock mode."""
    release_tag = _resolve_release_tag()
    res = verify_published_assets(
        repo="markmaxey/notebookbridge",
        tag=release_tag,
        mock_mode=True,
    )
    assert res["status"] == "ok"
    assert res["tag"] == release_tag
    assert len(res["assets"]) >= 4
    for asset in res["assets"]:
        assert asset["available"] is True


@pytest.mark.live_smoke
def test_published_packages_probe_live():
    """Opt-in live probe verifying published release assets on GitHub Releases."""
    if not os.getenv("NOTEBOOKLM_CHECK_PUBLISHED") and not os.getenv("NOTEBOOKLM_LIVE_SMOKE"):
        pytest.skip(
            "Opt-in live published package probe skipped. Set NOTEBOOKLM_CHECK_PUBLISHED=true."
        )

    release_tag = _resolve_release_tag()
    res = verify_published_assets(
        repo="markmaxey/notebookbridge",
        tag=release_tag,
        mock_mode=False,
    )
    assert res["status"] == "ok", f"Release metadata query failed: {res.get('error')}"
    assert len(res["assets"]) > 0, f"No assets found in release {release_tag}"
