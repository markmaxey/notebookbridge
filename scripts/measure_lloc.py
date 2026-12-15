#!/usr/bin/env python3
"""Codebase Logical Lines of Code (LLOC) telemetry calculator.

Measures logical lines of code across production source, test suites, and automation
scripts using Python's standard library tokenize and ast modules.
Excludes comments, blank lines, whitespace, formatting continuations, and docstrings.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import sys
import tokenize
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_PATH = ROOT_DIR / "docs" / "architecture" / "6_Development_View.md"
MIN_TABLE_PARTS = 6


def _extract_docstring_lines(tree: ast.AST) -> set[int]:
    """Collect line numbers spanned by leading docstring expressions."""
    lines: set[int] = set()
    for node in ast.walk(tree):
        if (
            isinstance(
                node,
                ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
            )
            and node.body
            and isinstance(node.body[0], ast.Expr)
        ):
            val = node.body[0].value
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                start = getattr(node.body[0], "lineno", None)
                end = getattr(node.body[0], "end_lineno", start)
                if start is not None and end is not None:
                    lines.update(range(start, end + 1))
    return lines


def count_file_lloc(path: Path) -> int:
    """Count logical lines of code in a Python source file.

    Uses ast.parse to detect docstrings (leading string expressions in module, class,
    and function bodies) and tokenize.generate_tokens to count statement-ending
    NEWLINE tokens whose start line does not fall within a docstring span.
    """
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return 0

    try:
        tree = ast.parse(content, filename=str(path))
    except SyntaxError:
        return 0

    docstring_lines = _extract_docstring_lines(tree)
    lloc = 0
    try:
        for tok in tokenize.generate_tokens(io.StringIO(content).readline):
            if tok.type == tokenize.NEWLINE and tok.start[0] not in docstring_lines:
                lloc += 1
    except (tokenize.TokenError, IndentationError):
        pass

    return lloc


def measure_repo_lloc(root_dir: Path) -> dict[str, int]:
    """Measure LLOC separately for 'src', 'tests', and 'scripts' in root_dir."""
    result: dict[str, int] = {"src": 0, "tests": 0, "scripts": 0, "total": 0}

    for key, folder in (("src", "src"), ("tests", "tests"), ("scripts", "scripts")):
        target = root_dir / folder
        if target.is_dir():
            py_files = [
                p
                for p in target.rglob("*.py")
                if not any(
                    part.startswith(".") or part == "__pycache__"
                    for part in p.relative_to(target).parts
                )
            ]
            count = sum(count_file_lloc(f) for f in py_files)
            result[key] = count

    result["total"] = result["src"] + result["tests"] + result["scripts"]
    return result


def update_docs(docs_path: Path, metrics: dict[str, int]) -> bool:
    """Update LLOC table in 6_Development_View.md with measured counts."""
    if not docs_path.is_file():
        return False

    content = docs_path.read_text(encoding="utf-8")

    mapping = {
        "**Production Source**": metrics["src"],
        "**Test Suites**": metrics["tests"],
        "**Automation Scripts**": metrics["scripts"],
    }

    lines = content.splitlines(keepends=True)
    new_lines = []
    updated_scopes: set[str] = set()

    for line in lines:
        parts = [p.strip() for p in line.strip().split("|")]
        if len(parts) >= MIN_TABLE_PARTS and parts[1] in mapping:
            scope = parts[1]
            count = mapping[scope]
            parts[3] = f"{count:,}"
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
            new_lines.append("| " + " | ".join(parts[1:-1]) + " |" + eol)
            updated_scopes.add(scope)
        else:
            new_lines.append(line)

    if updated_scopes == set(mapping):
        docs_path.write_text("".join(new_lines), encoding="utf-8")
        return True
    return False


def check_docs(docs_path: Path, metrics: dict[str, int]) -> tuple[bool, str]:
    """Verify that LLOC table in 6_Development_View.md matches measured counts."""
    if not docs_path.is_file():
        return False, f"Docs file not found: {docs_path}"

    content = docs_path.read_text(encoding="utf-8")

    mapping = {
        "**Production Source**": ("src", "Production Source"),
        "**Test Suites**": ("tests", "Test Suites"),
        "**Automation Scripts**": ("scripts", "Automation Scripts"),
    }

    errors: list[str] = []
    found = dict.fromkeys(mapping, False)

    for line in content.splitlines():
        parts = [p.strip() for p in line.strip().split("|")]
        if len(parts) >= MIN_TABLE_PARTS and parts[1] in mapping:
            scope = parts[1]
            key, label = mapping[scope]
            found[scope] = True
            raw_val = parts[3].strip("`").replace(",", "")
            if not raw_val.isdigit():
                errors.append(
                    f"{label}: found non-numeric value '{parts[3]}' (expected {metrics[key]:,})"
                )
            elif int(raw_val) != metrics[key]:
                errors.append(
                    f"{label}: docs has {raw_val} LLOC, but measured {metrics[key]:,} LLOC"
                )

    for scope, (_, label) in mapping.items():
        if not found[scope]:
            errors.append(f"Table row for {label} not found in {docs_path}")

    if errors:
        return False, "; ".join(errors)
    return True, "LLOC metrics table in docs matches codebase measurements"


def format_table_report(metrics: dict[str, int]) -> str:
    """Format ASCII-only informational LLOC report."""
    return (
        "============================================================\n"
        "Codebase Logical Lines of Code (LLOC) Telemetry\n"
        "============================================================\n"
        f"Production Source (src/):       {metrics['src']:>10,} LLOC\n"
        f"Test Suites (tests/):           {metrics['tests']:>10,} LLOC\n"
        f"Automation Scripts (scripts/):  {metrics['scripts']:>10,} LLOC\n"
        "------------------------------------------------------------\n"
        f"Total Codebase:                 {metrics['total']:>10,} LLOC\n"
        "============================================================"
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for measure_lloc.py."""
    parser = argparse.ArgumentParser(
        description="Measure logical lines of code (LLOC) in Python repository."
    )
    parser.add_argument(
        "--root-dir",
        type=Path,
        default=ROOT_DIR,
        help="Root repository directory (defaults to repo root).",
    )
    parser.add_argument(
        "--docs-path",
        type=Path,
        default=DEFAULT_DOCS_PATH,
        help="Path to 6_Development_View.md (defaults to docs/architecture/6_Development_View.md).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output metrics as JSON.",
    )
    parser.add_argument(
        "--update-docs",
        action="store_true",
        help="Update the LLOC table in 6_Development_View.md.",
    )
    parser.add_argument(
        "--check-docs",
        action="store_true",
        help="Verify the LLOC table in 6_Development_View.md matches live measurements.",
    )

    args = parser.parse_args(argv)

    metrics = measure_repo_lloc(args.root_dir)

    if args.update_docs:
        success = update_docs(args.docs_path, metrics)
        if success:
            print(f"[OK] Updated LLOC table in {args.docs_path}")
        else:
            print(
                f"[ERROR] Failed to update LLOC table in {args.docs_path}",
                file=sys.stderr,
            )
            return 1

    if args.check_docs:
        valid, msg = check_docs(args.docs_path, metrics)
        if not valid:
            print(f"[FAIL] LLOC documentation check failed: {msg}", file=sys.stderr)
            return 1
        if not args.json:
            print(f"[OK] {msg}")

    if args.json:
        print(json.dumps(metrics, indent=2))
        return 0

    if not args.update_docs and not args.check_docs:
        print(format_table_report(metrics))

    return 0


if __name__ == "__main__":
    sys.exit(main())
