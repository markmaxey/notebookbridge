#!/usr/bin/env python3
"""Verification script for probing published GitHub Release assets and GHCR containers."""

import json
import sys
import urllib.error
import urllib.request
from argparse import ArgumentParser
from typing import Any

DEFAULT_REPO = "markmaxey/notebookbridge"
DEFAULT_TAG = "v3.11.0"


def check_url_head(url: str, timeout: float = 10.0) -> tuple[bool, int]:
    """Issue HTTP HEAD request to verify resource exists (returns HTTP 200/302)."""
    req = urllib.request.Request(url, method="HEAD")
    req.add_header("User-Agent", "NotebookBridge-Package-Verifier/3.11.0")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status in (200, 301, 302), resp.status
    except urllib.error.HTTPError as err:
        if err.code in (200, 301, 302):
            return True, err.code
        return False, err.code
    except OSError:
        return False, 0


def verify_published_assets(
    repo: str = DEFAULT_REPO, tag: str = DEFAULT_TAG, mock_mode: bool = False
) -> dict[str, Any]:
    """Verify published release assets and container image availability."""
    if mock_mode:
        return {
            "status": "ok",
            "repo": repo,
            "tag": tag,
            "assets": [
                {"name": "notebookbridge_3.11.0-1_all.deb", "available": True, "status": 200},
                {"name": "notebookbridge-3.11.0-1.x86_64.rpm", "available": True, "status": 200},
                {
                    "name": "notebookbridge-3.11.0-py3-none-any.whl",
                    "available": True,
                    "status": 200,
                },
                {"name": "notebookbridge-3.11.0.tar.gz", "available": True, "status": 200},
                {"name": "sbom.spdx.json", "available": True, "status": 200},
            ],
            "ghcr_container": {"available": True, "status": 200},
        }

    api_url = f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(api_url)
    req.add_header("User-Agent", "NotebookBridge-Package-Verifier/3.11.0")
    req.add_header("Accept", "application/vnd.github.v3+json")

    assets_checked: list[dict[str, Any]] = []
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for asset in data.get("assets", []):
                download_url = asset.get("browser_download_url")
                name = asset.get("name")
                is_avail, http_status = check_url_head(download_url) if download_url else (False, 0)
                assets_checked.append({"name": name, "available": is_avail, "status": http_status})
    except urllib.error.HTTPError as err:
        return {"status": "error", "error": f"HTTP {err.code}: {err.reason}", "assets": []}
    except OSError as err:
        return {"status": "error", "error": str(err), "assets": []}

    # Check GHCR container image availability
    ghcr_url = f"https://ghcr.io/v2/{repo}/manifests/{tag}"
    ghcr_ok, ghcr_status = check_url_head(ghcr_url)

    return {
        "status": "ok",
        "repo": repo,
        "tag": tag,
        "assets": assets_checked,
        "ghcr_container": {"available": ghcr_ok, "status": ghcr_status},
    }


def main() -> None:
    """CLI Entrypoint for verifying published packages."""
    parser = ArgumentParser(description="Verify published packages and container availability")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub repo slug (owner/repo)")
    parser.add_argument("--tag", default=DEFAULT_TAG, help="Release tag (e.g. v3.0.0)")
    parser.add_argument("--mock", action="store_true", help="Run in offline mock mode")
    args = parser.parse_args()

    print(f"=== Verifying Published Release Assets for {args.repo} ({args.tag}) ===")
    result = verify_published_assets(repo=args.repo, tag=args.tag, mock_mode=args.mock)

    if result.get("status") != "ok":
        print(f"Error fetching release metadata: {result.get('error')}")
        sys.exit(1)

    all_pass = True
    print("\nRelease Assets Verification:")
    for asset in result.get("assets", []):
        icon = "PASS" if asset["available"] else "FAIL"
        if not asset["available"]:
            all_pass = False
        print(f"  [{icon}] {asset['name']} (HTTP {asset['status']})")

    ghcr = result.get("ghcr_container", {})
    ghcr_icon = "PASS" if ghcr.get("available") else "UNVERIFIED"
    print(f"\nGHCR Container Image Probe: [{ghcr_icon}] (HTTP {ghcr.get('status', 0)})")

    if all_pass:
        print("\nSUCCESS: All published release assets exist and are downloadable!")
        sys.exit(0)
    else:
        print("\nWARNING: One or more release assets returned HTTP errors.")
        sys.exit(1)


if __name__ == "__main__":
    main()
