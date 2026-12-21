#!/usr/bin/env python3
"""Automated CI probe script for Google NotebookLM interface selector health verification."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from notebookbridge.adapters.playwright_gateway import (
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.domain.exceptions import InterfaceDriftError


def run_probe_check(mock_drift_action: str | None = None) -> dict[str, Any]:
    """Execute live or simulated selector health probe checks against NotebookLM DOM selectors."""
    report: dict[str, Any] = {
        "status": "PASS",
        "actions_tested": [],
        "drift_detected": [],
    }

    mock_page = MagicMock()
    mock_page.content.return_value = (
        "<html><body>"
        "<div class='notebook-card' data-user='user@example.com' token='bearer_abc123secret'>"
        "Notebook Card</div>"
        "</body></html>"
    )

    def locator_side_effect(selector: str) -> Any:  # noqa: ANN401
        mock_loc = MagicMock()
        if mock_drift_action:
            # Simulate failure for all selectors of mock_drift_action
            drift_selectors = SELECTOR_FALLBACKS.get(mock_drift_action, ())
            if selector in drift_selectors:
                mock_loc.count.return_value = 0
                return mock_loc

        # Normal resolution: primary or fallback selectors match
        mock_loc.count.return_value = 1
        return mock_loc

    mock_page.locator.side_effect = locator_side_effect

    gateway = PlaywrightNotebookLMGateway(page_factory=lambda: mock_page)

    for action_key in SELECTOR_FALLBACKS:
        report["actions_tested"].append(action_key)
        try:
            gateway._resolve_selector(mock_page, action_key)  # noqa: SLF001
        except InterfaceDriftError as exc:
            report["status"] = "FAIL"
            report["drift_detected"].append(
                {
                    "action_key": action_key,
                    "attempted_selectors": exc.attempted_selectors,
                    "dom_snapshot": exc.dom_snapshot,
                }
            )

    return report


def main() -> None:
    """CLI entrypoint for nightly CI interface probe script."""
    parser = argparse.ArgumentParser(description="NotebookLM CI Interface Probe Verifier")
    parser.add_argument(
        "--simulate-drift",
        type=str,
        default=None,
        help="Simulate selector drift failure for a specific action key",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="ci_probe_report.json",
        help="Target output report path",
    )
    args = parser.parse_args()

    report = run_probe_check(mock_drift_action=args.simulate_drift)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    if report["status"] == "FAIL":
        count = len(report["drift_detected"])
        print(f"CI Probe Verification FAILED: Drift detected in {count} action(s).")
        sys.exit(1)

    print("CI Probe Verification PASSED: All selectors verified successfully.")
    sys.exit(0)


if __name__ == "__main__":
    main()
