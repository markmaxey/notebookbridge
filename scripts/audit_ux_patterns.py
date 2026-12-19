#!/usr/bin/env python3
"""Static UX, Flet layout, and lazy-import AST/regex gate for NotebookBridge."""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

BANNED_LEGACY_UI_STRINGS: tuple[str, ...] = (
    "UC-1",
    "UC-2",
    "UC-3",
    "ST-1",
    "ST-2",
    "ST-3",
    "Consolidation Mode",
    "Seed Web URL",
    "[? Guide]",
    "STT",
    "Enable STT Fallback",
    "Scan Path",
    "Add to Wizard",
    "Import, Process & Export",
    "dry_run=True",
)

LEGACY_ALIAS_CONTAINER_NAMES: frozenset[str] = frozenset(
    {
        "_LEGACY_VIEW_ALIASES",
        "_LEGACY_TOPIC_ALIASES",
        "LEGACY_TOPIC_ALIASES",
        "LEGACY_VIEW_ALIASES",
        "LEGACY_USE_CASE_MAPPINGS",
        "_LEGACY_DESTINATION_ALIASES",
        "legacy_map",
    }
)

CLI_BANNED_TOPLEVEL_MODULES: frozenset[str] = frozenset(
    {
        "flet",
        "httpx",
        "yaml",
        "bs4",
        "trafilatura",
        "pdfplumber",
        "pytesseract",
        "playwright",
        "faster_whisper",
    }
)

CLI_BANNED_TOPLEVEL_SYMBOLS: frozenset[str] = frozenset(
    {
        "ObsidianExporter",
        "ConsolidationService",
        "SingleNotebookCompactionEngine",
        "MultiNotebookConsolidationEngine",
        "NotebookSyncCoordinator",
        "SourceLibraryService",
        "DiagnosticExporter",
    }
)

APP_BANNED_TOPLEVEL_MODULES: frozenset[str] = frozenset(
    {
        "PIL",
        "pdfplumber",
        "docx",
        "python-docx",
        "pptx",
        "python-pptx",
        "openpyxl",
    }
)

APP_BANNED_TOPLEVEL_SYMBOLS: frozenset[str] = frozenset(
    {
        "PlaywrightNotebookLMGateway",
        "CompositeDocumentParser",
        "OCREngineAdapter",
    }
)

_UNVIRTUALIZED_LIST_TOKENS: tuple[str, ...] = (
    "candidate_list",
    "source_list",
    "item_list",
    "staged_list",
)


def _is_type_checking_guard(node: ast.If) -> bool:
    test = node.test
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return True
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _is_constant_true(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _is_truthy_non_none(node: ast.AST | None) -> bool:
    if node is None:
        return False
    return not (isinstance(node, ast.Constant) and node.value in (None, False))


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def _full_attr_name(node: ast.AST) -> str:
    parts: list[str] = []
    cur: ast.AST | None = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _check_bare_except_pass(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        is_broad = node.type is None or (
            isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}
        )
        if is_broad and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            errors.append(
                f"{rel}:{node.lineno}: bare except Exception/BaseException: pass is banned in gui/"
            )
    return errors


def _check_dialog_and_overlay_calls(tree: ast.Module, rel: str) -> list[str]:
    if rel == "src/notebookbridge/gui/universal_app.py":
        return []
    errors: list[str] = []
    banned_suffixes = ("overlay.append", ".show_dialog", ".pop_dialog")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        full = _full_attr_name(node.func)
        if full.endswith(banned_suffixes):
            errors.append(
                f"{rel}:{node.lineno}: direct '{full}(...)' is banned outside universal_app.py"
            )
    return errors


def _check_unvirtualized_column_assign(node: ast.Assign, rel: str) -> list[str]:
    if not isinstance(node.value, ast.Call):
        return []
    cname = _full_attr_name(node.value.func)
    if cname not in {"ft.Column", "Column"}:
        return []
    errors: list[str] = []
    for target in node.targets:
        t_name = _full_attr_name(target).lower()
        if any(tok in t_name for tok in _UNVIRTUALIZED_LIST_TOKENS):
            errors.append(
                f"{rel}:{node.lineno}: '{t_name}' must use virtualized ft.ListView, not ft.Column"
            )
    return errors


def _find_container_kind(node: ast.Call) -> str | None:
    cname = _full_attr_name(node.func)
    if cname in {"ft.Column", "Column"}:
        if any(kw.arg == "scroll" and _is_truthy_non_none(kw.value) for kw in node.keywords):
            return "scrollable ft.Column"
    elif cname in {"ft.Row", "Row"} and any(
        kw.arg == "wrap" and _is_constant_true(kw.value) for kw in node.keywords
    ):
        return "ft.Row(wrap=True)"
    return None


def _check_flet_layout_rules(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    check_unvirtualized = rel in {
        "src/notebookbridge/gui/views/add_sync_wizard.py",
        "src/notebookbridge/gui/views/source_library.py",
    }
    for node in ast.walk(tree):
        if check_unvirtualized and isinstance(node, ast.Assign):
            errors.extend(_check_unvirtualized_column_assign(node, rel))
        if not isinstance(node, ast.Call):
            continue
        container_kind = _find_container_kind(node)
        if container_kind is None:
            continue
        controls_list = next(
            (kw.value for kw in node.keywords if kw.arg == "controls"),
            None,
        )
        if not isinstance(controls_list, ast.List):
            continue
        errors.extend(
            f"{rel}:{child.lineno}: expand=True on child inside {container_kind} "
            "causes Flet layout failure"
            for child in controls_list.elts
            if isinstance(child, ast.Call)
            and any(ckw.arg == "expand" and _is_constant_true(ckw.value) for ckw in child.keywords)
        )
    return errors


def _collect_alias_constant_lines(tree: ast.Module) -> set[int]:
    """Return line numbers belonging to explicit legacy alias map definitions."""
    exempt_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            names = {_full_attr_name(t).split(".")[-1] for t in node.targets}
            if names & LEGACY_ALIAS_CONTAINER_NAMES:
                start = getattr(node, "lineno", 0)
                end = getattr(node, "end_lineno", start)
                exempt_lines.update(range(start, end + 1))
        elif isinstance(node, ast.AnnAssign):
            name = _full_attr_name(node.target).split(".")[-1]
            if name in LEGACY_ALIAS_CONTAINER_NAMES:
                start = getattr(node, "lineno", 0)
                end = getattr(node, "end_lineno", start)
                exempt_lines.update(range(start, end + 1))
    return exempt_lines


def _check_banned_ui_strings(tree: ast.Module, rel: str) -> list[str]:
    exempt_lines = _collect_alias_constant_lines(tree)
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if node.lineno in exempt_lines:
            continue
        val = node.value
        if rel == "src/notebookbridge/gui/help_linker.py" and val == "Import, Process & Export":
            continue
        errors.extend(
            f"{rel}:{node.lineno}: banned legacy UI string {banned!r} in active gui code"
            for banned in BANNED_LEGACY_UI_STRINGS
            if banned in val
        )
    return errors


def _check_import_stmt(
    stmt: ast.Import | ast.ImportFrom,
    rel: str,
    banned_modules: frozenset[str],
    banned_symbols: frozenset[str],
    *,
    ban_views_subpkg: bool,
) -> list[str]:
    errors: list[str] = []
    if isinstance(stmt, ast.Import):
        for alias in stmt.names:
            root_mod = alias.name.split(".")[0]
            if root_mod in banned_modules or alias.name in banned_modules:
                errors.append(f"{rel}:{stmt.lineno}: banned heavy top-level import '{alias.name}'")
            if ban_views_subpkg and alias.name.startswith(("notebookbridge.gui.views", "views.")):
                errors.append(f"{rel}:{stmt.lineno}: banned top-level views import '{alias.name}'")
        return errors

    mod = stmt.module or ""
    root_mod = mod.split(".")[0]
    if root_mod in banned_modules or mod in banned_modules:
        errors.append(f"{rel}:{stmt.lineno}: banned heavy top-level import from '{mod}'")
    if ban_views_subpkg and (
        mod == "views" or mod.startswith(("notebookbridge.gui.views", "views."))
    ):
        errors.append(f"{rel}:{stmt.lineno}: banned top-level views import from '{mod}'")
    errors.extend(
        f"{rel}:{stmt.lineno}: banned heavy top-level symbol import '{alias.name}'"
        for alias in stmt.names
        if alias.name in banned_symbols
    )
    return errors


def _check_banned_top_level_imports(
    tree: ast.Module,
    rel: str,
    banned_modules: frozenset[str],
    banned_symbols: frozenset[str],
    *,
    ban_views_subpkg: bool = False,
) -> list[str]:
    errors: list[str] = []
    stack: list[ast.stmt] = list(reversed(tree.body))
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, ast.If):
            if _is_type_checking_guard(stmt):
                continue
            stack.extend(reversed(stmt.orelse))
            stack.extend(reversed(stmt.body))
        elif isinstance(stmt, ast.Import | ast.ImportFrom):
            errors.extend(
                _check_import_stmt(
                    stmt,
                    rel,
                    banned_modules,
                    banned_symbols,
                    ban_views_subpkg=ban_views_subpkg,
                )
            )
    return errors


def _check_e2e_sleeps(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        full = _full_attr_name(node.func)
        cname = _call_name(node)
        if full == "time.sleep" or cname == "wait_for_timeout":
            errors.append(
                f"{rel}:{node.lineno}: banned '{full or cname}' in tests/e2e/gui/; "
                "use Playwright expect/wait_for"
            )
    return errors


def _audit_gui_files(root: Path) -> list[str]:
    errors: list[str] = []
    gui_dir = root / "src" / "notebookbridge" / "gui"
    if not gui_dir.is_dir():
        return errors
    for py_file in sorted(gui_dir.rglob("*.py")):
        rel = py_file.relative_to(root).as_posix()
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
        errors.extend(_check_bare_except_pass(tree, rel))
        errors.extend(_check_dialog_and_overlay_calls(tree, rel))
        errors.extend(_check_flet_layout_rules(tree, rel))
        errors.extend(_check_banned_ui_strings(tree, rel))
    return errors


def audit_repository(root: Path) -> list[str]:
    """Run all 6 static UX/Flet/Import AST checks across the repository."""
    errors = _audit_gui_files(root)

    cli_init = root / "src" / "notebookbridge" / "cli" / "__init__.py"
    if cli_init.is_file():
        rel = cli_init.relative_to(root).as_posix()
        tree = ast.parse(cli_init.read_text(encoding="utf-8"), filename=rel)
        errors.extend(
            _check_banned_top_level_imports(
                tree, rel, CLI_BANNED_TOPLEVEL_MODULES, CLI_BANNED_TOPLEVEL_SYMBOLS
            )
        )

    app_py = root / "src" / "notebookbridge" / "gui" / "universal_app.py"
    if app_py.is_file():
        rel = app_py.relative_to(root).as_posix()
        tree = ast.parse(app_py.read_text(encoding="utf-8"), filename=rel)
        errors.extend(
            _check_banned_top_level_imports(
                tree,
                rel,
                APP_BANNED_TOPLEVEL_MODULES,
                APP_BANNED_TOPLEVEL_SYMBOLS,
                ban_views_subpkg=True,
            )
        )

    for doc_rel in ("docs/HELP_GUI.md", "docs/USER_GUIDE.md"):
        doc_path = root / doc_rel
        if doc_path.is_file():
            for idx, line in enumerate(doc_path.read_text(encoding="utf-8").splitlines(), start=1):
                errors.extend(
                    f"{doc_rel}:{idx}: banned legacy UI string {banned!r} in user documentation"
                    for banned in BANNED_LEGACY_UI_STRINGS
                    if banned in line
                )

    e2e_gui_dir = root / "tests" / "e2e" / "gui"
    if e2e_gui_dir.is_dir():
        for py_file in sorted(e2e_gui_dir.rglob("*.py")):
            rel = py_file.relative_to(root).as_posix()
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=rel)
            errors.extend(_check_e2e_sleeps(tree, rel))

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit UX, Flet, and lazy-import AST patterns.")
    parser.add_argument("--root", type=Path, default=ROOT_DIR, help="Repository root directory.")
    args = parser.parse_args(argv)

    errors = audit_repository(args.root.resolve())
    if errors:
        print(f"[FAIL] UX/Flet/Import AST gate found {len(errors)} violation(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("[OK] UX/Flet/Import AST gate passed with 0 violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
