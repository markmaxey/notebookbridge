#!/usr/bin/env python3
"""Offline documentation navigation, Gherkin domain organization, and Mermaid integrity verifier."""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

APPROVED_TEST_DOMAINS: tuple[str, ...] = (
    "core_domain",
    "setup_presets",
    "sources_discovery",
    "processing_targets",
    "audio_studio",
    "monitoring_diagnostics",
    "security_resilience",
    "e2e",
    "packaging_ci",
)

EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        ".idea",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "dist",
        "build",
        "htmlcov",
        "node_modules",
        "test-results",
        ".scratch",
        "state",
        "downloads",
        "graphify-out",
    }
)

PROHIBITED_LINK_TARGETS: frozenset[str] = frozenset(
    {
        "state.json",
        "config.json",
        "requirements.txt",
        "diagnostics.zip",
        "robots.txt",
    }
)

THIRD_PARTY_HOMEPAGES: dict[str, str] = {
    "Google NotebookLM": "https://notebooklm.google.com",
    "AnythingLLM": "https://anythingllm.com",
    "Obsidian": "https://obsidian.md",
    "Logseq": "https://logseq.com",
    "Flet": "https://flet.dev",
    "Playwright": "https://playwright.dev",
    "FastAPI": "https://fastapi.tiangolo.com",
    "PyInstaller": "https://pyinstaller.org",
    "uv": "https://docs.astral.sh/uv/",
    "Ruff": "https://docs.astral.sh/ruff/",
    "ty": "https://docs.astral.sh/ty/",
    "pytest-bdd": "https://pytest-bdd.readthedocs.io",
    "pytest": "https://docs.pytest.org",
    "Mermaid": "https://mermaid.js.org",
    "Tesseract": "https://github.com/tesseract-ocr/tesseract",
    "Pillow": "https://python-pillow.org",
    "faster-whisper": "https://github.com/SYSTRAN/faster-whisper",
    "Whisper": "https://github.com/SYSTRAN/faster-whisper",
    "BeautifulSoup": "https://www.crummy.com/software/BeautifulSoup/",
    "Google Drive": "https://drive.google.com",
    "Microsoft OneDrive": "https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage",
    "Dropbox": "https://www.dropbox.com",
    "CycloneDX": "https://cyclonedx.org",
    "SPDX": "https://spdx.dev",
    "GitHub Actions": "https://github.com/features/actions",
    "Docker": "https://www.docker.com",
}

SNAKE_CASE_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
LEGACY_PREFIX_RE = re.compile(r"^(?:\d+[a-z]?_|layer\d+_(?:\d+_)?)", re.IGNORECASE)

TOC_MIN_LINES = 80
TOC_MIN_HEADINGS = 4
DOMAIN_PATH_PARTS = 2
ARCHIVE_PATH_PARTS = 2
WSJF_TABLE_COLUMNS = 8

MERMAID_VALID_HEADERS = (
    "flowchart",
    "graph",
    "sequencediagram",
    "classdiagram",
    "statediagram",
    "erdiagram",
    "c4context",
    "c4container",
    "c4component",
    "gantt",
    "pie",
    "gitgraph",
)


@dataclass(frozen=True)
class DocsIntegrityReport:
    """Aggregated integrity audit result."""

    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    checked_dirs: int
    checked_docs: int
    checked_features: int

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0


def _is_in_archive(rel_path: Path) -> bool:
    return (
        len(rel_path.parts) >= ARCHIVE_PATH_PARTS
        and rel_path.parts[0] == "docs"
        and rel_path.parts[1] == "archive"
    )


def _strip_code_segments(markdown_text: str) -> str:
    without_fences = re.sub(r"```.*?```", "", markdown_text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]+`", "CODE", without_fences)


def _github_heading_slug(heading_text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", "", heading_text).strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", cleaned)
    return cleaned.replace(" ", "-")


def _collect_markdown_anchors(markdown_text: str) -> set[str]:
    anchors: set[str] = set()
    slug_counts: Counter[str] = Counter()
    in_code_block = False

    for line in markdown_text.splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        for explicit_id in re.findall(
            r"""<a\s+[^>]*id\s*=\s*["']([^"']+)["']""",
            line,
            re.IGNORECASE,
        ):
            anchors.add(explicit_id.lower())

        heading_match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if heading_match:
            base_slug = _github_heading_slug(heading_match.group(1))
            count = slug_counts[base_slug]
            slug_counts[base_slug] += 1
            anchors.add(base_slug if count == 0 else f"{base_slug}-{count}")

    return anchors


def _iter_functional_dirs(root_dir: Path) -> list[Path]:
    dirs: list[Path] = []
    for current_str, dirnames, _filenames in os.walk(root_dir):
        current = Path(current_str)
        rel = current.relative_to(root_dir)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in EXCLUDED_DIRS and (not d.startswith(".") or d == ".github")
        )
        if rel == Path():
            dirs.append(current)
            continue
        if _is_in_archive(rel):
            if rel == Path("docs/archive"):
                dirs.append(current)
            dirnames[:] = []
            continue
        if rel == Path("tests/fixtures/sample_sources"):
            dirnames[:] = []
            continue
        dirs.append(current)
    return sorted(dirs)


def _iter_active_markdown_files(root_dir: Path) -> list[Path]:
    docs: list[Path] = []
    for current_str, dirnames, filenames in os.walk(root_dir):
        current = Path(current_str)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in EXCLUDED_DIRS and (not d.startswith(".") or d == ".github")
        )
        rel = current.relative_to(root_dir)
        if _is_in_archive(rel):
            dirnames[:] = []
            continue
        docs.extend(current / fname for fname in sorted(filenames) if fname.endswith(".md"))
    return sorted(docs)


def _validate_relative_links(doc_path: Path, root_dir: Path) -> list[str]:
    errors: list[str] = []
    rel_doc = doc_path.relative_to(root_dir)
    text = _strip_code_segments(doc_path.read_text(encoding="utf-8"))
    for target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", text):
        target_stripped = target.strip()
        if not target_stripped or target_stripped.startswith(
            ("http://", "https://", "mailto:", "#")
        ):
            continue
        path_part = target_stripped.split("#", 1)[0].strip()
        if not path_part:
            continue
        if Path(path_part).name in PROHIBITED_LINK_TARGETS:
            errors.append(
                f"Prohibited virtual/runtime artifact hyperlink in {rel_doc}: '{target_stripped}'"
            )
            continue
        resolved = Path(os.path.normpath(doc_path.parent / path_part))
        if not resolved.exists():
            errors.append(f"Broken relative file hyperlink in {rel_doc}: '{target_stripped}'")
    return errors


def audit_folder_readmes(root_dir: Path) -> list[str]:
    """Verify every functional directory has a README.md (INDEX.md for .github)."""
    errors: list[str] = []
    func_dirs = _iter_functional_dirs(root_dir)
    func_dir_set = set(func_dirs)

    def _index_name(rel_path: Path) -> str:
        # GitHub renders .github/README.md as the repo landing page, shadowing root README.md.
        return "INDEX.md" if rel_path == Path(".github") else "README.md"

    for folder in func_dirs:
        rel_folder = folder.relative_to(root_dir)
        index_name = _index_name(rel_folder)
        readme = folder / index_name
        if not readme.exists():
            errors.append(f"Functional directory missing {index_name}: {rel_folder.as_posix()}")
            continue
        errors.extend(_validate_relative_links(readme, root_dir))

        if rel_folder == Path():
            continue

        parent = folder.parent
        parent_index = _index_name(parent.relative_to(root_dir))
        parent_readme = parent / parent_index
        if parent not in func_dir_set or not parent_readme.exists():
            continue

        parent_text = _strip_code_segments(parent_readme.read_text(encoding="utf-8"))
        child_link = f"{folder.name}/{index_name}"
        if child_link not in parent_text:
            parent_rel = parent.relative_to(root_dir).as_posix()
            errors.append(
                f"Parent README {parent_rel}/{parent_index} missing child link to '{child_link}'"
            )

    return errors


def _count_subheadings(lines: list[str]) -> int:
    in_code_block = False
    heading_count = 0
    for line in lines:
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if not in_code_block and re.match(r"^#{2,3}\s+\S+", line):
            heading_count += 1
    return heading_count


def audit_tables_of_contents(root_dir: Path) -> list[str]:
    """Verify active docs (>= 80 lines or >= 4 headings) include a valid Table of Contents."""
    errors: list[str] = []
    for doc_path in _iter_active_markdown_files(root_dir):
        rel_doc = doc_path.relative_to(root_dir).as_posix()
        text = doc_path.read_text(encoding="utf-8")
        lines = text.splitlines()

        if len(lines) < TOC_MIN_LINES and _count_subheadings(lines) < TOC_MIN_HEADINGS:
            continue

        toc_match = re.search(
            r"^##\s+(?:Table of Contents|Contents)\s*$",
            text,
            flags=re.MULTILINE | re.IGNORECASE,
        )
        if not toc_match:
            errors.append(f"Active non-trivial doc missing '## Table of Contents': {rel_doc}")
            continue

        after_toc = text[toc_match.end() :]
        next_h2 = re.search(r"^##\s+", after_toc, flags=re.MULTILINE)
        toc_block = after_toc[: next_h2.start()] if next_h2 else after_toc
        toc_anchors = re.findall(r"\]\(#([^)]+)\)", toc_block)
        if not toc_anchors:
            errors.append(f"Table of Contents has no anchor links in {rel_doc}")
            continue

        valid_anchors = _collect_markdown_anchors(text)
        errors.extend(
            f"Broken Table of Contents anchor '#{anchor}' in {rel_doc}"
            for anchor in toc_anchors
            if anchor.lower() not in valid_anchors
        )

    return errors


def _extract_prose_for_third_party_scan(raw: str) -> str:
    in_fence = False
    prose_lines: list[str] = []
    raw_lines = raw.splitlines()
    for idx, line in enumerate(raw_lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith("#"):
            continue
        if idx + 1 < len(raw_lines) and re.match(r"^\s*\|?[\s:-]+\|", raw_lines[idx + 1]):
            continue
        if re.match(r"^\s*\|?[\s:-]+\|", line):
            continue
        prose_lines.append(line)
    return "\n".join(prose_lines)


def audit_third_party_links(root_dir: Path) -> list[str]:
    """Verify first prose mention of registered 3rd-party products hyperlinks to homepage."""
    errors: list[str] = []
    sorted_products = sorted(THIRD_PARTY_HOMEPAGES.items(), key=lambda kv: len(kv[0]), reverse=True)

    for doc_path in _iter_active_markdown_files(root_dir):
        if doc_path.name == "CHANGELOG.md":
            continue
        rel_doc = doc_path.relative_to(root_dir).as_posix()
        raw = doc_path.read_text(encoding="utf-8")
        prose_text = _extract_prose_for_third_party_scan(raw)
        linked_matches = list(re.finditer(r"\[([^\]]+)\]\((https?://[^)]+)\)", raw))

        masked_scan = re.sub(r"`[^`\n]+`", " ", prose_text)
        masked_scan = re.sub(r"\[[^\]]+\]\([^)]+\)", " ", masked_scan)

        for product, homepage in sorted_products:
            pattern = re.compile(rf"(?<![A-Za-z0-9_.-]){re.escape(product)}(?![A-Za-z0-9_.-])")
            if not pattern.search(masked_scan):
                continue

            has_canonical_link = any(
                pattern.search(m.group(1)) and homepage.rstrip("/") in m.group(2)
                for m in linked_matches
            )
            if not has_canonical_link:
                errors.append(
                    f"Third-party product '{product}' mentioned without homepage link "
                    f"({homepage}) in {rel_doc}"
                )
            masked_scan = pattern.sub(" ", masked_scan)

    return errors


def _parse_wsjf_planned_features(root_dir: Path) -> set[str]:
    adr_path = root_dir / "docs" / "adr" / "0009-wsjf-feature-prioritization-matrix.md"
    if not adr_path.exists():
        return set()
    planned: set[str] = set()
    for line in adr_path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|") or "Planned" not in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < WSJF_TABLE_COLUMNS or "Planned" not in cells[-1]:
            continue
        for match in re.findall(r"([a-zA-Z0-9_./-]+\.feature)", cells[3]):
            planned.add(Path(match).name)
    return planned


def _extract_feature_str_consts(tree: ast.Module) -> dict[str, str]:
    consts: dict[str, str] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and node.value.value.endswith(".feature")
        ):
            consts[node.targets[0].id] = node.value.value
    return consts


def _extract_bound_feature_paths(py_path: Path) -> list[str]:
    text = py_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []

    str_consts = _extract_feature_str_consts(tree)
    paths: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func_name = (
            node.func.id
            if isinstance(node.func, ast.Name)
            else node.func.attr
            if isinstance(node.func, ast.Attribute)
            else ""
        )
        if func_name not in {"scenarios", "scenario"}:
            continue
        arg0 = node.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            paths.append(arg0.value)
        elif isinstance(arg0, ast.Name) and arg0.id in str_consts:
            paths.append(str_consts[arg0.id])

    return list(dict.fromkeys(paths or list(str_consts.values())))


def _check_cross_file_test_imports(py_path: Path, rel_py: str) -> list[str]:
    errors: list[str] = []
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8"))
    except SyntaxError as exc:
        return [f"Syntax error parsing {rel_py}: {exc}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            errors.extend(
                f"Cross-file test import '{alias.name}' forbidden in {rel_py}"
                for alias in node.names
                if ".test_" in alias.name or alias.name.startswith("test_")
            )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if (
                ".test_" in mod
                or any(a.name.startswith("test_") for a in node.names)
                or Path(mod.replace(".", "/")).name.startswith("test_")
            ):
                errors.append(f"Cross-file test import from '{mod}' forbidden in {rel_py}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "import_module"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
            and ("test_" in node.args[0].value)
        ):
            errors.append(
                f"Dynamic cross-file test import '{node.args[0].value}' forbidden in {rel_py}"
            )
    return errors


def _collect_domain_features(features_dir: Path) -> tuple[dict[str, Path], list[str]]:
    errors: list[str] = []
    domain_features: dict[str, Path] = {}
    for feature_path in sorted(features_dir.rglob("*.feature")):
        rel = feature_path.relative_to(features_dir)
        if len(rel.parts) != DOMAIN_PATH_PARTS:
            errors.append(
                f"Feature file must sit exactly under tests/features/<domain>/: {rel.as_posix()}"
            )
            continue
        domain = rel.parts[0]
        if domain not in APPROVED_TEST_DOMAINS:
            errors.append(f"Unapproved test domain '{domain}' for feature {rel.as_posix()}")
            continue
        stem = feature_path.stem
        if LEGACY_PREFIX_RE.match(stem) or not SNAKE_CASE_NAME_RE.match(stem):
            errors.append(
                f"Non-canonical feature filename '{rel.as_posix()}' "
                "(must be snake_case without numeric or layer prefixes)"
            )
        domain_features[rel.as_posix()] = feature_path
    return domain_features, errors


def _collect_step_bindings(
    root_dir: Path,
    step_defs_dir: Path,
    domain_features: dict[str, Path],
) -> tuple[dict[str, list[str]], list[str]]:
    errors: list[str] = []
    step_bindings: dict[str, list[str]] = {}
    for py_path in sorted(step_defs_dir.rglob("test_*.py")):
        rel = py_path.relative_to(step_defs_dir)
        rel_full = py_path.relative_to(root_dir).as_posix()
        errors.extend(_check_cross_file_test_imports(py_path, rel_full))

        if len(rel.parts) != DOMAIN_PATH_PARTS:
            errors.append(
                f"Step file must sit exactly under tests/step_defs/<domain>/: {rel.as_posix()}"
            )
            continue
        domain = rel.parts[0]
        if domain not in APPROVED_TEST_DOMAINS:
            errors.append(f"Unapproved test domain '{domain}' for step file {rel.as_posix()}")
            continue

        stem = py_path.stem.removeprefix("test_")
        if LEGACY_PREFIX_RE.match(stem) or not SNAKE_CASE_NAME_RE.match(stem):
            errors.append(
                f"Non-canonical step filename '{rel.as_posix()}' "
                "(must be test_<snake_case>.py without numeric or layer prefixes)"
            )

        expected_feature_rel = f"{domain}/{stem}.feature"
        if expected_feature_rel not in domain_features:
            errors.append(
                f"Orphan/unbound step file {rel_full}: expected feature "
                f"tests/features/{expected_feature_rel} does not exist"
            )
            continue

        bound_names = [Path(b).name for b in _extract_bound_feature_paths(py_path)]
        if f"{stem}.feature" not in bound_names:
            errors.append(f"Step file {rel_full} does not bind expected feature '{stem}.feature'")
        if len(bound_names) > 1:
            errors.append(
                f"Multi-feature binding forbidden in {rel_full}: binds {bound_names}; "
                "enforce 1:1 parity"
            )
        step_bindings.setdefault(expected_feature_rel, []).append(rel_full)
    return step_bindings, errors


def _collect_e2e_bindings(
    root_dir: Path,
    e2e_dir: Path,
    domain_features: dict[str, Path],
) -> tuple[dict[str, list[str]], list[str]]:
    errors: list[str] = []
    e2e_bindings: dict[str, list[str]] = {}
    if not e2e_dir.exists():
        return e2e_bindings, errors

    for py_path in sorted(e2e_dir.rglob("test_*.py")):
        rel_full = py_path.relative_to(root_dir).as_posix()
        if LEGACY_PREFIX_RE.match(py_path.stem.removeprefix("test_")):
            errors.append(f"Legacy numeric prefix in E2E test filename forbidden: {rel_full}")
        for bound_str in _extract_bound_feature_paths(py_path):
            fname = Path(bound_str).name
            for mrel in (k for k in domain_features if k.endswith(f"/{fname}")):
                is_approved_cross = (
                    rel_full == "tests/e2e/gui/test_gui_full_matrix_e2e.py"
                    and mrel == "packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature"
                )
                if not mrel.startswith("e2e/") and not is_approved_cross:
                    errors.append(
                        f"E2E runner {rel_full} binds non-e2e feature {mrel} "
                        "(only test_gui_full_matrix_e2e.py has cross-domain approval)"
                    )
                e2e_bindings.setdefault(mrel, []).append(rel_full)
    return e2e_bindings, errors


def audit_gherkin_organization(root_dir: Path) -> list[str]:
    """Enforce 9-domain Gherkin/step_defs structure, canonical naming, and 1:1 parity."""
    features_dir = root_dir / "tests" / "features"
    step_defs_dir = root_dir / "tests" / "step_defs"
    tests_dir = root_dir / "tests"

    if not features_dir.exists() or not step_defs_dir.exists():
        return ["Missing tests/features/ or tests/step_defs/ directory"]

    errors: list[str] = []
    errors.extend(
        f"Root-level test file forbidden directly under tests/: {p.name}"
        for p in sorted(tests_dir.glob("test_*.py"))
    )
    errors.extend(
        f"Root-level feature file forbidden directly under tests/features/: {p.name}"
        for p in sorted(features_dir.glob("*.feature"))
    )
    errors.extend(
        f"Root-level step file forbidden directly under tests/step_defs/: {p.name}"
        for p in sorted(step_defs_dir.glob("test_*.py"))
    )

    domain_features, feat_errors = _collect_domain_features(features_dir)
    errors.extend(feat_errors)

    step_bindings, step_errors = _collect_step_bindings(root_dir, step_defs_dir, domain_features)
    errors.extend(step_errors)

    e2e_bindings, e2e_errors = _collect_e2e_bindings(root_dir, tests_dir / "e2e", domain_features)
    errors.extend(e2e_errors)

    planned_feature_names = _parse_wsjf_planned_features(root_dir)
    for rel_feature, feature_path in domain_features.items():
        if feature_path.name in planned_feature_names:
            continue
        if rel_feature.startswith("e2e/"):
            if rel_feature not in step_bindings and rel_feature not in e2e_bindings:
                errors.append(f"Unbound E2E feature file: tests/features/{rel_feature}")
        elif len(step_bindings.get(rel_feature, [])) != 1:
            errors.append(
                f"Non-E2E feature tests/features/{rel_feature} lacks strict 1:1 step binding "
                f"(found: {step_bindings.get(rel_feature, [])})"
            )

    return errors


def _audit_adr_active_features(
    adr_0009: Path,
    features_dir: Path,
    trace_text: str,
    planned_names: set[str],
) -> list[str]:
    errors: list[str] = []
    if not adr_0009.exists():
        return errors

    for line in adr_0009.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < WSJF_TABLE_COLUMNS:
            continue
        status = cells[-1]
        if any(skip in status for skip in ("Planned", "Superseded", "Removed", "Status")):
            continue
        for match in re.findall(r"([a-zA-Z0-9_./-]+\.feature)", cells[3]):
            fname = Path(match).name
            if fname in planned_names:
                continue
            if not list(features_dir.rglob(fname)):
                errors.append(f"ADR 0009 active feature missing on disk: {match}")
            if fname not in trace_text:
                errors.append(
                    f"ADR 0009 active feature missing in tests/features/README.md: {fname}"
                )
    return errors


def audit_traceability_atlas(root_dir: Path) -> list[str]:
    """Verify Capability/Feature -> .feature -> step traceability in tests/features/README.md."""
    trace_readme = root_dir / "tests" / "features" / "README.md"
    if not trace_readme.exists():
        return ["Missing traceability hub: tests/features/README.md"]

    errors = _validate_relative_links(trace_readme, root_dir)
    trace_text = trace_readme.read_text(encoding="utf-8")
    planned_names = _parse_wsjf_planned_features(root_dir)

    features_dir = root_dir / "tests" / "features"
    for fpath in sorted(features_dir.rglob("*.feature")):
        rel = fpath.relative_to(features_dir).as_posix()
        if fpath.name not in trace_text and rel not in trace_text:
            errors.append(
                f"Feature file tests/features/{rel} is missing from tests/features/README.md"
            )

    adr_0009 = root_dir / "docs" / "adr" / "0009-wsjf-feature-prioritization-matrix.md"
    errors.extend(_audit_adr_active_features(adr_0009, features_dir, trace_text, planned_names))
    return errors


def _validate_mermaid_line(
    stripped: str,
    *,
    is_sequence: bool,
    rel_doc: str,
    line_no: int,
) -> tuple[int, list[str]]:
    errors: list[str] = []
    depth_delta = 0

    errors.extend(
        f"Quotes inside pipe-delimited Mermaid edge label at {rel_doc}:{line_no}"
        for pipe_label in re.findall(r"-->\|([^|]+)\|", stripped)
        if '"' in pipe_label or "'" in pipe_label
    )

    if stripped.startswith("subgraph "):
        depth_delta = 1
        rest = stripped.removeprefix("subgraph ").strip()
        if "[" not in rest and (" " in rest or "/" in rest or "&" in rest or "-" in rest):
            errors.append(
                f"Unquoted multi-word Mermaid subgraph at {rel_doc}:{line_no}: '{stripped}'"
            )
    elif stripped.startswith(("alt ", "opt ", "loop ", "par ", "critical ", "break ")):
        depth_delta = 1
    elif stripped == "end":
        depth_delta = -1

    if is_sequence and re.match(r"^(?:actor|participant)\s+", stripped):
        alias_part = stripped.split(" as ", 1)[1] if " as " in stripped else stripped
        if "(" in alias_part or ")" in alias_part or " + " in alias_part or " -> " in alias_part:
            errors.append(
                f"Unsupported symbol in sequenceDiagram participant alias at {rel_doc}:{line_no}"
            )

    return depth_delta, errors


def _validate_single_mermaid_block(block: str, rel_doc: str, start_line: int) -> list[str]:
    lines = [ln for ln in block.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    if not lines:
        return [f"Empty Mermaid block at {rel_doc}:{start_line}"]

    header = lines[0].strip().lower()
    if not any(header.startswith(valid) for valid in MERMAID_VALID_HEADERS):
        return [f"Unknown Mermaid diagram header '{lines[0].strip()}' at {rel_doc}:{start_line}"]

    errors: list[str] = []
    is_sequence = header.startswith("sequencediagram")
    block_depth = 0

    for offset, raw_line in enumerate(lines[1:], start=1):
        delta, line_errors = _validate_mermaid_line(
            raw_line.strip(),
            is_sequence=is_sequence,
            rel_doc=rel_doc,
            line_no=start_line + offset,
        )
        errors.extend(line_errors)
        block_depth += delta
        if block_depth < 0:
            errors.append(f"Unbalanced Mermaid 'end' at {rel_doc}:{start_line + offset}")
            block_depth = 0

    if block_depth != 0:
        errors.append(f"Unclosed Mermaid block (missing 'end') in {rel_doc}:{start_line}")

    return errors


def audit_mermaid_syntax(root_dir: Path) -> list[str]:
    """Validate Mermaid blocks offline across all active Markdown docs."""
    errors: list[str] = []
    for doc_path in _iter_active_markdown_files(root_dir):
        rel_doc = doc_path.relative_to(root_dir).as_posix()
        lines = doc_path.read_text(encoding="utf-8").splitlines()
        in_mermaid = False
        start_line = 0
        buf: list[str] = []

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not in_mermaid and stripped.startswith("```mermaid"):
                in_mermaid = True
                start_line = idx
                buf = []
            elif in_mermaid and stripped == "```":
                errors.extend(_validate_single_mermaid_block("\n".join(buf), rel_doc, start_line))
                in_mermaid = False
                buf = []
            elif in_mermaid:
                buf.append(line)

        if in_mermaid:
            errors.append(f"Unclosed ```mermaid fence starting at {rel_doc}:{start_line}")

    return errors


def run_all_checks(root_dir: Path | None = None) -> DocsIntegrityReport:
    """Execute all documentation, Gherkin organization, traceability, and Mermaid checks."""
    target_root = (root_dir or ROOT_DIR).resolve()
    errors: list[str] = []
    errors.extend(audit_folder_readmes(target_root))
    errors.extend(audit_tables_of_contents(target_root))
    errors.extend(audit_third_party_links(target_root))
    errors.extend(audit_gherkin_organization(target_root))
    errors.extend(audit_traceability_atlas(target_root))
    errors.extend(audit_mermaid_syntax(target_root))

    checked_dirs = len(_iter_functional_dirs(target_root))
    checked_docs = len(_iter_active_markdown_files(target_root))
    features_dir = target_root / "tests" / "features"
    checked_features = len(list(features_dir.rglob("*.feature"))) if features_dir.exists() else 0

    return DocsIntegrityReport(
        errors=tuple(errors),
        warnings=(),
        checked_dirs=checked_dirs,
        checked_docs=checked_docs,
        checked_features=checked_features,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Verify repository folder READMEs, TOCs, 3rd-party links, "
            "Gherkin layout, and Mermaid syntax."
        )
    )
    parser.add_argument("--root", type=Path, default=ROOT_DIR, help="Repository root path.")
    parser.add_argument("--json", action="store_true", help="Print JSON report.")
    args = parser.parse_args()

    report = run_all_checks(args.root)
    if args.json:
        print(
            json.dumps(
                {
                    "passed": report.passed,
                    "checked_dirs": report.checked_dirs,
                    "checked_docs": report.checked_docs,
                    "checked_features": report.checked_features,
                    "errors": list(report.errors),
                },
                indent=2,
            )
        )
    elif report.passed:
        print(
            f"[OK] Documentation & Gherkin integrity checks passed "
            f"({report.checked_dirs} dirs, {report.checked_docs} docs, "
            f"{report.checked_features} features)."
        )
    else:
        print("Documentation Integrity Failures Found:", file=sys.stderr)
        for err in report.errors:
            print(f"  - {err}", file=sys.stderr)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
