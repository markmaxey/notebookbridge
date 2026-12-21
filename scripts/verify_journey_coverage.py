#!/usr/bin/env python3
"""Verify canonical GUI journey IDs in docs/USER_JOURNEYS_GUI.md against pytest-bdd tags."""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = ROOT_DIR / "docs" / "USER_JOURNEYS_GUI.md"
DEFAULT_FEATURES_DIR = ROOT_DIR / "tests" / "features"
DEFAULT_VIEWS_DIR = ROOT_DIR / "src" / "notebookbridge" / "gui" / "views"
DEFAULT_TESTS_DIR = ROOT_DIR / "tests"

JOURNEY_ID_RE = re.compile(r"^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$")
JOURNEY_TAG_RE = re.compile(r"@journey:([^\s]+)")
ISSUE_TAG_RE = re.compile(r"@issue:([1-9][0-9]*)")
SEPARATOR_ROW_RE = re.compile(r"^\|[\s:|\-]+\|$")


@dataclass(frozen=True)
class HandlerRecord:
    file_name: str
    class_name: str
    handler_name: str
    lineno: int
    referenced: bool


@dataclass(frozen=True)
class CatalogEntry:
    journey_id: str
    lineno: int
    is_regression: bool


@dataclass(frozen=True)
class ScenarioBinding:
    rel_path: str
    lineno: int
    issue_tags: tuple[str, ...]


def _ascii(text: str) -> str:
    return text.encode("ascii", errors="replace").decode("ascii")


def _is_regression_id(journey_id: str) -> bool:
    parts = journey_id.split("-", 1)
    return len(parts) == 2 and parts[1].startswith("R")  # noqa: PLR2004


def _record_catalog_id(
    raw_id: str,
    lineno: int,
    rel_label: str,
    entries: dict[str, CatalogEntry],
    errors: list[str],
) -> None:
    if not raw_id:
        errors.append(f"{rel_label}:{lineno}: malformed empty journey ID in catalog table")
        return
    if not JOURNEY_ID_RE.match(raw_id):
        errors.append(
            f"{rel_label}:{lineno}: malformed journey ID '{_ascii(raw_id)}' "
            "(expected ^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$)"
        )
        return
    if raw_id in entries:
        prev = entries[raw_id]
        errors.append(
            f"{rel_label}:{lineno}: duplicate journey ID '{raw_id}' "
            f"(first defined on line {prev.lineno})"
        )
        return
    entries[raw_id] = CatalogEntry(
        journey_id=raw_id,
        lineno=lineno,
        is_regression=_is_regression_id(raw_id),
    )


def parse_catalog(catalog_path: Path) -> tuple[dict[str, CatalogEntry], list[str]]:
    """Parse canonical journey IDs from Markdown tables with a 'Journey ID' column."""
    errors: list[str] = []
    entries: dict[str, CatalogEntry] = {}
    if not catalog_path.is_file():
        return entries, [f"Catalog file not found: {_ascii(str(catalog_path))}"]

    in_journey_table = False
    awaiting_separator = False
    rel_label = _ascii(catalog_path.name)

    for lineno, raw_line in enumerate(
        catalog_path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        line = raw_line.strip()
        if not line.startswith("|"):
            in_journey_table = False
            awaiting_separator = False
            continue

        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells:
            continue

        if not in_journey_table:
            if cells[0].strip("`* ").lower() == "journey id":
                in_journey_table = True
                awaiting_separator = True
            continue

        if awaiting_separator:
            awaiting_separator = False
            if SEPARATOR_ROW_RE.match(line):
                continue

        _record_catalog_id(cells[0].strip("`* ").strip(), lineno, rel_label, entries, errors)

    return entries, errors


def _extract_tags(line: str) -> tuple[list[str], list[str]]:
    journeys = JOURNEY_TAG_RE.findall(line)
    issues = ISSUE_TAG_RE.findall(line)
    return journeys, issues


def _scan_feature_file(
    feature_file: Path,
    features_dir: Path,
    bindings: dict[str, list[ScenarioBinding]],
    errors: list[str],
) -> None:
    try:
        rel_path = _ascii(feature_file.relative_to(features_dir).as_posix())
    except ValueError:
        rel_path = _ascii(str(feature_file))

    feature_journeys: list[str] = []
    feature_issues: list[str] = []
    pending_journeys: list[str] = []
    pending_issues: list[str] = []

    for lineno, raw_line in enumerate(
        feature_file.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("@"):
            journeys, issues = _extract_tags(stripped)
            pending_journeys.extend(journeys)
            pending_issues.extend(issues)
        elif stripped.startswith("Feature:"):
            feature_journeys, feature_issues = list(pending_journeys), list(pending_issues)
            pending_journeys.clear()
            pending_issues.clear()
        elif stripped.startswith(("Scenario:", "Scenario Outline:")):
            scenario_journeys = feature_journeys + pending_journeys
            scenario_issues = tuple(dict.fromkeys(feature_issues + pending_issues))
            pending_journeys.clear()
            pending_issues.clear()
            for jid in scenario_journeys:
                if not JOURNEY_ID_RE.match(jid):
                    errors.append(
                        f"{rel_path}:{lineno}: malformed @journey:{_ascii(jid)} tag "
                        "(expected ^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$)"
                    )
                else:
                    bindings[jid].append(
                        ScenarioBinding(
                            rel_path=rel_path, lineno=lineno, issue_tags=scenario_issues
                        )
                    )
        elif stripped.startswith("Rule:"):
            pending_journeys.clear()
            pending_issues.clear()


def scan_features(
    features_dir: Path,
) -> tuple[dict[str, list[ScenarioBinding]], list[str]]:
    """Scan Gherkin .feature files for @journey:<ID> and @issue:<N> tag bindings."""
    bindings: dict[str, list[ScenarioBinding]] = defaultdict(list)
    errors: list[str] = []
    if not features_dir.is_dir():
        return bindings, [f"Features directory not found: {_ascii(str(features_dir))}"]

    for feature_file in sorted(features_dir.rglob("*.feature")):
        _scan_feature_file(feature_file, features_dir, bindings, errors)

    return bindings, errors


def verify_journey_coverage(
    catalog_path: Path,
    features_dir: Path,
    *,
    allow_planned: bool = False,
) -> tuple[list[str], dict[str, int]]:
    """Run all catalog and Gherkin journey coverage checks."""
    catalog, errors = parse_catalog(catalog_path)
    bindings, scan_errors = scan_features(features_dir)
    errors.extend(scan_errors)

    mapped_count = 0
    regression_total = 0
    regression_verified = 0

    for jid, entry in sorted(catalog.items()):
        if entry.is_regression:
            regression_total += 1
        scenario_bindings = bindings.get(jid, [])
        if not scenario_bindings:
            if not allow_planned:
                errors.append(
                    f"Unmapped catalog journey '{jid}' (line {entry.lineno}): "
                    f"missing @journey:{jid} scenario in {_ascii(str(features_dir))}"
                )
            continue

        mapped_count += 1
        if entry.is_regression:
            has_issue = any(bool(binding.issue_tags) for binding in scenario_bindings)
            if has_issue:
                regression_verified += 1
            else:
                first = scenario_bindings[0]
                errors.append(
                    f"Regression journey '{jid}' ({first.rel_path}:{first.lineno}) "
                    "is missing required @issue:<N> tag"
                )

    for jid in sorted(bindings):
        if jid not in catalog:
            first = bindings[jid][0]
            errors.append(
                f"Orphan @journey:{jid} tag at {first.rel_path}:{first.lineno}: "
                "ID not present in catalog"
            )

    stats = {
        "catalog_total": len(catalog),
        "mapped_total": mapped_count,
        "regression_total": regression_total,
        "regression_verified": regression_verified,
    }
    return errors, stats


def audit_gui_handlers(
    views_dir: Path,
    tests_dir: Path,
) -> tuple[list[HandlerRecord], dict[str, int]]:
    """Audit class-level on_*/_on_* event handlers in GUI views against test references."""
    if not views_dir.is_dir():
        return [], {"total": 0, "referenced": 0, "unreferenced": 0}

    test_identifiers: set[str] = set()
    if tests_dir.is_dir():
        ident_re = re.compile(r"\b_?on_[A-Za-z0-9_]+\b")
        for test_file in sorted(tests_dir.rglob("*.py")):
            text = test_file.read_text(encoding="utf-8", errors="ignore")
            test_identifiers.update(ident_re.findall(text))

    records: list[HandlerRecord] = []
    for view_file in sorted(views_dir.glob("*.py")):
        if view_file.name == "__init__.py":
            continue
        tree = ast.parse(view_file.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            records.extend(
                HandlerRecord(
                    file_name=_ascii(view_file.name),
                    class_name=_ascii(node.name),
                    handler_name=_ascii(item.name),
                    lineno=item.lineno,
                    referenced=item.name in test_identifiers,
                )
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
                and item.name.startswith(("on_", "_on_"))
            )

    referenced = sum(1 for r in records if r.referenced)
    stats = {
        "total": len(records),
        "referenced": referenced,
        "unreferenced": len(records) - referenced,
    }
    return records, stats


def _print_handler_audit(views_dir: Path, tests_dir: Path) -> None:
    records, h_stats = audit_gui_handlers(views_dir, tests_dir)
    total = h_stats["total"]
    referenced = h_stats["referenced"]
    unreferenced = h_stats["unreferenced"]
    pct = (referenced / total * 100.0) if total else 0.0
    print(
        f"[INFO] GUI handler audit: {referenced}/{total} ({pct:.1f}%) "
        f"directly referenced in tests/, {unreferenced} not directly referenced."
    )
    for rec in records:
        if not rec.referenced:
            print(f"  - {rec.file_name}:{rec.lineno} {rec.class_name}.{rec.handler_name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify canonical GUI journey IDs and @journey:<ID> pytest-bdd tag bindings."
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help="Path to docs/USER_JOURNEYS_GUI.md catalog.",
    )
    parser.add_argument(
        "--features-dir",
        type=Path,
        default=DEFAULT_FEATURES_DIR,
        help="Directory containing Gherkin .feature files.",
    )
    parser.add_argument(
        "--views-dir",
        type=Path,
        default=DEFAULT_VIEWS_DIR,
        help="Directory containing GUI view modules for --check-handlers.",
    )
    parser.add_argument(
        "--tests-dir",
        type=Path,
        default=DEFAULT_TESTS_DIR,
        help="Directory containing test files scanned by --check-handlers.",
    )
    parser.add_argument(
        "--allow-planned",
        action="store_true",
        help="Allow unmapped catalog journeys while @journey:* backfill is in progress.",
    )
    parser.add_argument(
        "--check-handlers",
        action="store_true",
        help="Audit class-level on_*/_on_* event handlers in GUI views against tests/.",
    )
    args = parser.parse_args(argv)

    errors, stats = verify_journey_coverage(
        args.catalog.resolve(),
        args.features_dir.resolve(),
        allow_planned=args.allow_planned,
    )
    if errors:
        print(f"[FAIL] Journey coverage gate found {len(errors)} violation(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {_ascii(err)}", file=sys.stderr)
        if args.check_handlers:
            _print_handler_audit(args.views_dir.resolve(), args.tests_dir.resolve())
        return 1

    mode = "allow-planned" if args.allow_planned else "strict"
    print(
        "[OK] Journey coverage gate passed "
        f"({mode}): {stats['catalog_total']} catalog journey(s), "
        f"{stats['mapped_total']} mapped, "
        f"{stats['regression_verified']}/{stats['regression_total']} regression R-class verified."
    )
    if args.check_handlers:
        _print_handler_audit(args.views_dir.resolve(), args.tests_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
