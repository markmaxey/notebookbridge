#!/usr/bin/env python3
"""Static UX, Flet layout, and lazy-import AST/regex gate for NotebookBridge."""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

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

_BINDING_CONTROL_NAMES: frozenset[str] = frozenset(
    {
        "ft.Dropdown",
        "Dropdown",
        "ft.Checkbox",
        "Checkbox",
        "ft.Switch",
        "Switch",
    }
)
_INPUT_CONTROL_NAMES: frozenset[str] = frozenset(
    {"ft.TextField", "TextField", "ft.Dropdown", "Dropdown"}
)
_PROGRESS_BAR_NAMES: frozenset[str] = frozenset({"ft.ProgressBar", "ProgressBar"})
_FILE_PICKER_NAMES: frozenset[str] = frozenset({"ft.FilePicker", "FilePicker"})
_SAFE_UI_UPDATE_FUNCTIONS: frozenset[str] = frozenset(
    {"run_background_task", "_apply_mounted_update", "run_task"}
)
_STATUS_HELPER_TOKENS: tuple[str, ...] = (
    "status",
    "reset",
    "idle",
    "clear",
    "progress",
    "update",
)
_CUSTOM_FLET_BASE_NAMES: frozenset[str] = frozenset(
    {
        "ft.Control",
        "Control",
        "ft.Container",
        "Container",
        "ft.Column",
        "Column",
        "ft.Row",
        "Row",
        "ft.UserControl",
        "UserControl",
    }
)
_SYNC_IO_ATTR_NAMES: frozenset[str] = frozenset({"iterdir", "read_text", "write_text"})
_SYNC_WORKER_CALL_PREFIXES: tuple[str, ...] = ("scan_", "discover_")
_SYNC_WORKER_CALL_SUFFIXES: tuple[str, ...] = ("_worker",)
_TRANSITIVE_BLOCKING_SINKS: frozenset[str] = frozenset(
    {"sync_playwright", "execute_target_pipeline"}
)
_HELP_LOOKUP_METHODS: frozenset[str] = frozenset(
    {"open_topic", "get_help_markdown", "get_documentation_url", "open_help_in_browser"}
)
_MIN_ROW_INPUT_WIDTH: int = 120
_MIN_NESTED_SCROLL_RIGHT_CLEARANCE: int = 16
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_EXPLICIT_ANCHOR_RE = re.compile(r"""<a\s+[^>]*id\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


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


def _is_expand_positive(node: ast.AST | None) -> bool:
    if isinstance(node, ast.Constant):
        if node.value is True:
            return True
        if isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value > 0
    return False


def _is_zero_literal(node: ast.AST | None) -> bool:
    return (
        isinstance(node, ast.Constant)
        and not isinstance(node.value, bool)
        and isinstance(node.value, int | float)
        and node.value == 0
    )


def _get_controls_elts(node: ast.Call) -> list[ast.expr] | None:
    controls_node = next(
        (kw.value for kw in node.keywords if kw.arg == "controls"),
        node.args[0] if node.args else None,
    )
    if isinstance(controls_node, ast.List | ast.Tuple):
        return controls_node.elts
    return None


_WITH_SEMANTICS_MIN_ARGS = 2


def _unwrap_semantics_child(child: ast.Call) -> tuple[ast.Call, ast.expr | None]:
    """Unwrap ft.Semantics/with_semantics to inspect the inner control and expand kwarg."""
    cname = _full_attr_name(child.func)
    outer_expand = next((kw.value for kw in child.keywords if kw.arg == "expand"), None)
    if cname in {"ft.Semantics", "Semantics"}:
        inner = next((kw.value for kw in child.keywords if kw.arg == "content"), None)
        if isinstance(inner, ast.Call):
            return inner, outer_expand
    elif (
        cname == "with_semantics"
        and len(child.args) >= _WITH_SEMANTICS_MIN_ARGS
        and isinstance(child.args[1], ast.Call)
    ):
        return child.args[1], outer_expand
    return child, outer_expand


def _check_row_input_sizing(node: ast.Call, rel: str, *, is_wrap: bool) -> list[str]:
    elts = _get_controls_elts(node)
    if elts is None:
        return []
    errors: list[str] = []
    for raw_child in elts:
        if not isinstance(raw_child, ast.Call):
            continue
        child, outer_expand = _unwrap_semantics_child(raw_child)
        cname = _full_attr_name(child.func)
        if cname not in _INPUT_CONTROL_NAMES:
            continue
        expand_kw = outer_expand or next(
            (kw.value for kw in child.keywords if kw.arg == "expand"), None
        )
        has_expand = _is_expand_positive(expand_kw)
        if is_wrap:
            if has_expand:
                errors.append(
                    f"{rel}:{child.lineno}: expand=True on {cname} inside ft.Row(wrap=True) "
                    "collapses input control (grey collapsed input bug)"
                )
            continue
        width_kw = next((kw.value for kw in child.keywords if kw.arg == "width"), None)
        has_safe_width = False
        if width_kw is not None:
            if isinstance(width_kw, ast.Constant) and isinstance(width_kw.value, int | float):
                has_safe_width = width_kw.value >= _MIN_ROW_INPUT_WIDTH
            else:
                # Non-literal dynamic width expression (skip static false positive)
                has_safe_width = True
        if not has_expand and not has_safe_width:
            errors.append(
                f"{rel}:{child.lineno}: {cname} inside non-wrapping ft.Row requires expand=True "
                f"or explicit width>={_MIN_ROW_INPUT_WIDTH} (grey collapsed input bug)"
            )
    return errors


def _check_listview_scroll_mode(node: ast.Call, rel: str) -> list[str]:
    scroll_kw = next((kw.value for kw in node.keywords if kw.arg == "scroll"), None)
    if scroll_kw is None or not _is_truthy_non_none(scroll_kw):
        return [
            (
                f"{rel}:{node.lineno}: ft.ListView requires explicit scroll=ft.ScrollMode.ALWAYS "
                "or AUTO (hidden scrollbar bug)"
            )
        ]
    return []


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


def _collect_custom_control_assign_ids(tree: ast.Module, rel: str) -> set[int]:
    if rel.startswith("src/notebookbridge/gui/views/"):
        return set()
    return {
        id(sub)
        for cls_node in ast.walk(tree)
        if isinstance(cls_node, ast.ClassDef) and _is_custom_flet_control_subclass(cls_node)
        for sub in ast.walk(cls_node)
        if isinstance(sub, ast.Assign)
    }


def _has_right_clearance(node: ast.Call) -> bool:
    """Return True if a ListView or wrapping Container specifies right margin/padding >= 16."""
    for kw in node.keywords:
        if kw.arg not in {"padding", "margin"}:
            continue
        val = kw.value
        if (
            isinstance(val, ast.Constant)
            and isinstance(val.value, int | float)
            and val.value >= _MIN_NESTED_SCROLL_RIGHT_CLEARANCE
        ):
            return True
        if isinstance(val, ast.Call):
            right_kw = next((k.value for k in val.keywords if k.arg == "right"), None)
            if (
                isinstance(right_kw, ast.Constant)
                and isinstance(right_kw.value, int | float)
                and right_kw.value >= _MIN_NESTED_SCROLL_RIGHT_CLEARANCE
            ):
                return True
            if isinstance(right_kw, ast.Name) and right_kw.id != "":
                return True
            func_name = _full_attr_name(val.func)
            if func_name.endswith(("Padding.only", "Margin.only")) and right_kw is None:
                continue
            if (
                val.args
                and not val.keywords
                and isinstance(val.args[0], ast.Constant)
                and isinstance(val.args[0].value, int | float)
                and val.args[0].value >= _MIN_NESTED_SCROLL_RIGHT_CLEARANCE
            ):
                return True
    return False


def _check_nested_listview_clearance(col_node: ast.Call, rel: str) -> list[str]:
    """Flag ft.ListView(scroll=...) directly inside scrollable ft.Column without right clearance."""
    elts = _get_controls_elts(col_node)
    if elts is None:
        return []
    errors: list[str] = []
    for child in elts:
        if not isinstance(child, ast.Call):
            continue
        cname = _full_attr_name(child.func)
        if cname in {"ft.ListView", "ListView"}:
            has_scroll = any(
                kw.arg == "scroll" and _is_truthy_non_none(kw.value) for kw in child.keywords
            )
            if has_scroll and not _has_right_clearance(child):
                errors.append(
                    f"{rel}:{child.lineno}: nested ft.ListView inside scrollable ft.Column lacks "
                    "right-side clearance margin/padding "
                    f"(>={_MIN_NESTED_SCROLL_RIGHT_CLEARANCE}px)"
                )
    return errors


def _check_flet_layout_rules(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    check_unvirtualized = rel in {
        "src/notebookbridge/gui/views/add_sync_wizard.py",
        "src/notebookbridge/gui/views/source_library.py",
    }
    in_custom_control_assigns = _collect_custom_control_assign_ids(tree, rel)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and (
            check_unvirtualized or id(node) in in_custom_control_assigns
        ):
            errors.extend(_check_unvirtualized_column_assign(node, rel))
        if not isinstance(node, ast.Call):
            continue
        cname = _full_attr_name(node.func)
        if cname in {"ft.Row", "Row"}:
            is_wrap = any(kw.arg == "wrap" and _is_constant_true(kw.value) for kw in node.keywords)
            errors.extend(_check_row_input_sizing(node, rel, is_wrap=is_wrap))
        elif cname in {"ft.ListView", "ListView"}:
            errors.extend(_check_listview_scroll_mode(node, rel))
        container_kind = _find_container_kind(node)
        if container_kind is None:
            continue
        if container_kind == "scrollable ft.Column":
            errors.extend(_check_nested_listview_clearance(node, rel))
        elts = _get_controls_elts(node)
        if elts is None:
            continue
        errors.extend(
            f"{rel}:{child.lineno}: expand=True on child inside {container_kind} "
            "causes Flet layout failure"
            for child in elts
            if isinstance(child, ast.Call)
            and any(
                ckw.arg == "expand" and _is_expand_positive(ckw.value) for ckw in child.keywords
            )
        )
    return errors


def _check_progress_bars_and_status_helpers(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _full_attr_name(node.func) in _PROGRESS_BAR_NAMES:
            val_node = next(
                (kw.value for kw in node.keywords if kw.arg == "value"),
                node.args[0] if node.args else None,
            )
            if not _is_zero_literal(val_node):
                errors.append(
                    f"{rel}:{node.lineno}: ft.ProgressBar() must specify explicit value=0 or "
                    "value=0.0 (infinite spinner bug)"
                )
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            lname = node.name.lower()
            if not any(tok in lname for tok in _STATUS_HELPER_TOKENS):
                continue
            pos_args = node.args.posonlyargs + node.args.args
            defaults = node.args.defaults
            offset = len(pos_args) - len(defaults)
            for idx, default in enumerate(defaults):
                arg = pos_args[offset + idx]
                if (
                    arg.arg == "progress"
                    and isinstance(default, ast.Constant)
                    and default.value is None
                ):
                    errors.append(
                        f"{rel}:{node.lineno}: status helper '{node.name}' defaults "
                        "progress=None (infinite spinner bug)"
                    )
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
                if (
                    arg.arg == "progress"
                    and isinstance(default, ast.Constant)
                    and default.value is None
                ):
                    errors.append(
                        f"{rel}:{node.lineno}: status helper '{node.name}' defaults "
                        "progress=None (infinite spinner bug)"
                    )
    return errors


def _is_zero_arg_update_call(node: ast.Call) -> bool:
    return (
        isinstance(node.func, ast.Attribute)
        and node.func.attr == "update"
        and not node.args
        and not node.keywords
    )


def _collect_thread_target_violations(tree: ast.Module, rel: str) -> tuple[set[str], list[str]]:
    targets: set[str] = set()
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if _full_attr_name(node.func) not in {"threading.Thread", "Thread"}:
            continue
        target_kw = next((kw.value for kw in node.keywords if kw.arg == "target"), None)
        if isinstance(target_kw, ast.Name):
            targets.add(target_kw.id)
        elif isinstance(target_kw, ast.Attribute):
            targets.add(target_kw.attr)
        elif isinstance(target_kw, ast.Lambda):
            errors.extend(
                f"{rel}:{sub.lineno}: direct .update() inside threading.Thread target; "
                "use run_background_task / page.run_task / _apply_mounted_update"
                for sub in ast.walk(target_kw)
                if isinstance(sub, ast.Call) and _is_zero_arg_update_call(sub)
            )
    return targets, errors


def _func_creates_thread(func_node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        isinstance(sub, ast.Call) and _full_attr_name(sub.func) in {"threading.Thread", "Thread"}
        for sub in ast.walk(func_node)
    )


def _check_thread_updates_and_file_pickers(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    if rel != "src/notebookbridge/gui/universal_app.py":
        errors.extend(
            f"{rel}:{node.lineno}: ft.FilePicker() must only be instantiated in universal_app.py"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _full_attr_name(node.func) in _FILE_PICKER_NAMES
        )

    thread_targets, target_errors = _collect_thread_target_violations(tree, rel)
    errors.extend(target_errors)

    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name in _SAFE_UI_UPDATE_FUNCTIONS:
            continue
        if node.name not in thread_targets and not _func_creates_thread(node):
            continue
        errors.extend(
            f"{rel}:{sub.lineno}: direct '{_full_attr_name(sub.func)}()' in threaded context "
            f"'{node.name}'; use run_background_task / page.run_task / _apply_mounted_update"
            for sub in ast.walk(node)
            if isinstance(sub, ast.Call) and _is_zero_arg_update_call(sub)
        )
    return errors


def _check_sync_io_in_scope(nodes: list[ast.AST], rel: str, scope: str) -> list[str]:
    errors: list[str] = []
    seen: set[tuple[int, str]] = set()
    for node in nodes:
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr in _SYNC_IO_ATTR_NAMES:
                key = (node.lineno, node.func.attr)
                if key not in seen:
                    seen.add(key)
                    errors.append(
                        f"{rel}:{node.lineno}: synchronous '{node.func.attr}()' I/O banned in "
                        f"{scope}"
                    )
            elif _full_attr_name(node.func) in {
                "CompositeDocumentParser",
                "parsers.CompositeDocumentParser",
            }:
                key = (node.lineno, "CompositeDocumentParser")
                if key not in seen:
                    seen.add(key)
                    errors.append(
                        f"{rel}:{node.lineno}: synchronous 'CompositeDocumentParser()' banned in "
                        f"{scope}"
                    )
        elif isinstance(node, ast.ImportFrom) and any(
            alias.name == "CompositeDocumentParser" for alias in node.names
        ):
            key = (node.lineno, "import CompositeDocumentParser")
            if key not in seen:
                seen.add(key)
                errors.append(
                    f"{rel}:{node.lineno}: importing 'CompositeDocumentParser' banned in {scope}"
                )
    return errors


def _is_custom_flet_control_subclass(node: ast.ClassDef) -> bool:
    return any(_full_attr_name(base) in _CUSTOM_FLET_BASE_NAMES for base in node.bases)


def _check_sync_io_in_views_and_handlers(tree: ast.Module, rel: str) -> list[str]:
    if rel.startswith("src/notebookbridge/gui/views/"):
        return _check_sync_io_in_scope(list(ast.walk(tree)), rel, "gui/views/")
    errors: list[str] = []
    checked_handler_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and _is_custom_flet_control_subclass(node):
            errors.extend(
                _check_sync_io_in_scope(
                    list(ast.walk(node)),
                    rel,
                    f"custom Flet control subclass '{node.name}'",
                )
            )
            for sub in ast.walk(node):
                if isinstance(sub, ast.FunctionDef | ast.AsyncFunctionDef) and sub.name.startswith(
                    "_on_"
                ):
                    checked_handler_ids.add(id(sub))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.name.startswith("_on_")
            and id(node) not in checked_handler_ids
        ):
            errors.extend(
                _check_sync_io_in_scope(
                    list(ast.walk(node)), rel, f"UI-thread handler '{node.name}'"
                )
            )
    return errors


def _is_sync_worker_or_scan_call(name: str) -> bool:
    return name.startswith(_SYNC_WORKER_CALL_PREFIXES) or name.endswith(_SYNC_WORKER_CALL_SUFFIXES)


def _iter_sync_calls(nodes: list[ast.stmt]) -> Iterator[ast.Call]:
    """Yield ast.Call nodes in a handler body, excluding nested defs, lambdas, and classes."""
    stack: list[ast.AST] = list(reversed(nodes))
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue
        if isinstance(node, ast.Call):
            yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def _check_sync_worker_calls_in_handlers(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if not node.name.startswith("_on_"):
            continue
        for call in _iter_sync_calls(node.body):
            cname = _call_name(call)
            if _is_sync_worker_or_scan_call(cname):
                errors.append(
                    f"{rel}:{call.lineno}: synchronous '{cname}()' call in UI-thread handler "
                    f"'{node.name}'; dispatch via run_background_task or page.run_task"
                )
    return errors


def _collect_scoped_functions(
    tree: ast.Module,
) -> dict[tuple[str | None, str], ast.FunctionDef | ast.AsyncFunctionDef]:
    """Index top-level functions and class methods by (class_name | None, func_name)."""
    funcs: dict[tuple[str | None, str], ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            funcs[(None, stmt.name)] = stmt
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    funcs[(stmt.name, item.name)] = item
    return funcs


def _is_transitive_blocking_sink(name: str) -> bool:
    return name in _TRANSITIVE_BLOCKING_SINKS or name.endswith(_SYNC_WORKER_CALL_SUFFIXES)


def _resolve_local_callee(
    call: ast.Call,
    cur_cls: str | None,
    funcs: dict[tuple[str | None, str], ast.FunctionDef | ast.AsyncFunctionDef],
) -> tuple[str | None, str] | None:
    cname = _call_name(call)
    if (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "self"
        and (cur_cls, cname) in funcs
    ):
        return (cur_cls, cname)
    if isinstance(call.func, ast.Name) and (None, cname) in funcs:
        return (None, cname)
    return None


def _trace_handler_blocking_calls(
    handler_name: str,
    handler_node: ast.FunctionDef | ast.AsyncFunctionDef,
    cls_name: str | None,
    funcs: dict[tuple[str | None, str], ast.FunctionDef | ast.AsyncFunctionDef],
    rel: str,
) -> list[str]:
    visited: set[tuple[str | None, str]] = {(cls_name, handler_name)}
    stack = [(handler_node, cls_name, [handler_name])]
    reported: set[str] = set()
    errors: list[str] = []
    while stack:
        cur_node, cur_cls, chain = stack.pop()
        for call in _iter_sync_calls(cur_node.body):
            cname = _call_name(call)
            if not cname:
                continue
            if _is_transitive_blocking_sink(cname) and cname not in reported:
                if len(chain) > 1:
                    reported.add(cname)
                    path_str = " -> ".join([*chain, cname])
                    errors.append(
                        f"{rel}:{call.lineno}: transitive blocking call '{cname}()' reached "
                        f"from UI-thread handler '{handler_name}' via '{path_str}'; "
                        "dispatch via run_background_task"
                    )
                elif cname in _TRANSITIVE_BLOCKING_SINKS:
                    reported.add(cname)
                    errors.append(
                        f"{rel}:{call.lineno}: synchronous '{cname}()' call in UI-thread "
                        f"handler '{handler_name}'; dispatch via run_background_task"
                    )
            next_key = _resolve_local_callee(call, cur_cls, funcs)
            if next_key is not None and next_key not in visited:
                visited.add(next_key)
                stack.append((funcs[next_key], next_key[0], [*chain, next_key[1]]))
    return errors


def _expr_references_control_value(node: ast.AST) -> bool:
    return any(
        isinstance(sub, ast.Attribute)
        and sub.attr == "value"
        and isinstance(sub.value, ast.Attribute)
        and sub.value.attr == "control"
        for sub in ast.walk(node)
    )


def _collect_binding_change_handlers(cls_node: ast.ClassDef) -> set[str]:
    handlers: set[str] = set()
    for node in ast.walk(cls_node):
        if not isinstance(node, ast.Call):
            continue
        if _full_attr_name(node.func) not in _BINDING_CONTROL_NAMES:
            continue
        on_change = next((kw.value for kw in node.keywords if kw.arg == "on_change"), None)
        if (
            isinstance(on_change, ast.Attribute)
            and isinstance(on_change.value, ast.Name)
            and on_change.value.id == "self"
            and on_change.attr.startswith("_on_")
        ):
            handlers.add(on_change.attr)
    return handlers


def _collect_handler_control_writes(
    item: ast.FunctionDef | ast.AsyncFunctionDef,
    written: dict[str, int],
) -> None:
    skip_suffixes = ("_chk", "_dd", "_sw", "_checkbox", "_dropdown", "_switch")
    for sub in ast.walk(item):
        if not isinstance(sub, ast.Assign) or not _expr_references_control_value(sub.value):
            continue
        for target in sub.targets:
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
                and not target.attr.endswith(skip_suffixes)
            ):
                written.setdefault(target.attr, sub.lineno)


def _check_write_only_control_bindings(tree: ast.Module, rel: str) -> list[str]:
    errors: list[str] = []
    for cls_node in ast.walk(tree):
        if not isinstance(cls_node, ast.ClassDef):
            continue
        change_handlers = _collect_binding_change_handlers(cls_node)
        if not change_handlers:
            continue
        written: dict[str, int] = {}
        read_attrs: set[str] = set()
        for item in cls_node.body:
            if not isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            if item.name in change_handlers:
                _collect_handler_control_writes(item, written)
            elif item.name != "__init__":
                for sub in ast.walk(item):
                    if (
                        isinstance(sub, ast.Attribute)
                        and isinstance(sub.value, ast.Name)
                        and sub.value.id == "self"
                        and isinstance(sub.ctx, ast.Load)
                    ):
                        read_attrs.add(sub.attr)
        errors.extend(
            f"{rel}:{lineno}: write-only control backing attribute 'self.{attr}' "
            f"in '{cls_node.name}' is never read outside UI setup"
            for attr, lineno in sorted(written.items())
            if attr not in read_attrs
        )
    return errors


def _check_transitive_blocking_calls_in_handlers(tree: ast.Module, rel: str) -> list[str]:
    """Flag _on_* handlers that transitively reach blocking sinks without run_background_task."""
    funcs = _collect_scoped_functions(tree)
    errors: list[str] = []
    for (cls_name, func_name), handler_node in funcs.items():
        if func_name.startswith("_on_"):
            errors.extend(
                _trace_handler_blocking_calls(func_name, handler_node, cls_name, funcs, rel)
            )
    return errors


def _slugify_heading(text: str) -> str:
    cleaned = _HTML_TAG_RE.sub("", text).replace("`", "").strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")


def _extract_markdown_anchors(md_path: Path) -> set[str]:
    anchors: set[str] = set()
    in_code_block = False
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        for match in _EXPLICIT_ANCHOR_RE.finditer(line):
            anchors.add(match.group(1).lower())
        h_match = _HEADING_RE.match(line)
        if h_match:
            anchors.add(_slugify_heading(h_match.group(2)))
    return anchors


def _extract_topic_dict(cls_node: ast.ClassDef) -> ast.Dict | None:
    for stmt in cls_node.body:
        if (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.target.id == "TOPIC_TARGETS"
            and isinstance(stmt.value, ast.Dict)
        ):
            return stmt.value
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and stmt.targets[0].id == "TOPIC_TARGETS"
            and isinstance(stmt.value, ast.Dict)
        ):
            return stmt.value
    return None


def _parse_topic_targets(help_linker_path: Path) -> dict[str, tuple[str, str]]:
    tree = ast.parse(
        help_linker_path.read_text(encoding="utf-8"),
        filename=help_linker_path.as_posix(),
    )
    targets: dict[str, tuple[str, str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name != "HelpLinker":
            continue
        dict_node = _extract_topic_dict(node)
        if dict_node is None:
            continue
        for k_node, v_node in zip(dict_node.keys, dict_node.values, strict=True):
            if not isinstance(v_node, ast.Tuple) or len(v_node.elts) != 2:  # noqa: PLR2004
                continue
            doc_elt, anchor_elt = v_node.elts
            if (
                not isinstance(doc_elt, ast.Constant)
                or not isinstance(doc_elt.value, str)
                or not isinstance(anchor_elt, ast.Constant)
                or not isinstance(anchor_elt.value, str)
            ):
                continue
            doc_file, anchor = doc_elt.value, anchor_elt.value
            if isinstance(k_node, ast.Constant) and isinstance(k_node.value, str):
                targets[k_node.value] = (doc_file, anchor)
            elif isinstance(k_node, ast.Attribute) and isinstance(k_node.value, ast.Name):
                targets[f"{k_node.value.id}.{k_node.attr}"] = (doc_file, anchor)
    return targets


def _extract_help_call_key(node: ast.Call) -> str | None:
    if _call_name(node) not in _HELP_LOOKUP_METHODS or not node.args:
        return None
    arg0 = node.args[0]
    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
        return arg0.value
    if (
        isinstance(arg0, ast.Attribute)
        and isinstance(arg0.value, ast.Name)
        and arg0.value.id == "HelpTopic"
    ):
        return f"HelpTopic.{arg0.attr}"
    return None


def _check_help_linker_call_sites(root: Path, targets: dict[str, tuple[str, str]]) -> list[str]:
    gui_dir = root / "src" / "notebookbridge" / "gui"
    if not gui_dir.is_dir():
        return []
    errors: list[str] = []
    for py_file in sorted(gui_dir.rglob("*.py")):
        py_rel = py_file.relative_to(root).as_posix()
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=py_rel)
        errors.extend(
            f"{py_rel}:{node.lineno}: HelpLinker topic '{key}' not registered in "
            "HelpLinker.TOPIC_TARGETS"
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and (key := _extract_help_call_key(node)) is not None
            and key not in targets
        )
    return errors


def _check_help_linker_anchors(root: Path) -> list[str]:
    help_linker_path = root / "src" / "notebookbridge" / "gui" / "help_linker.py"
    if not help_linker_path.is_file():
        return []
    docs_dir = root / "docs"
    rel = help_linker_path.relative_to(root).as_posix()
    targets = _parse_topic_targets(help_linker_path)
    errors: list[str] = []
    anchor_cache: dict[str, set[str]] = {}
    for topic_key, (doc_filename, anchor) in sorted(targets.items()):
        doc_path = docs_dir / doc_filename
        if not doc_path.is_file():
            errors.append(
                f"{rel}: HelpLinker topic '{topic_key}' targets missing doc 'docs/{doc_filename}'"
            )
            continue
        if doc_filename not in anchor_cache:
            anchor_cache[doc_filename] = _extract_markdown_anchors(doc_path)
        anchor_slug = _slugify_heading(anchor)
        if anchor.lower() not in anchor_cache[doc_filename] and (
            anchor_slug not in anchor_cache[doc_filename]
        ):
            errors.append(
                f"{rel}: HelpLinker topic '{topic_key}' anchor '#{anchor}' not found in "
                f"'docs/{doc_filename}'"
            )
    errors.extend(_check_help_linker_call_sites(root, targets))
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


def _check_e2e_keyboard_type(tree: ast.Module, rel: str) -> list[str]:
    """Forbid bare page.keyboard.type() outside tests/e2e/gui/flet_helpers.py."""
    if rel == "tests/e2e/gui/flet_helpers.py":
        return []
    errors: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        full = _full_attr_name(node.func)
        if full.endswith("keyboard.type"):
            errors.append(
                f"{rel}:{node.lineno}: banned bare 'page.keyboard.type()' outside "
                "tests/e2e/gui/flet_helpers.py; use flet_helpers.fill_text_field"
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
        errors.extend(_check_progress_bars_and_status_helpers(tree, rel))
        errors.extend(_check_thread_updates_and_file_pickers(tree, rel))
        errors.extend(_check_sync_io_in_views_and_handlers(tree, rel))
        errors.extend(_check_sync_worker_calls_in_handlers(tree, rel))
        errors.extend(_check_transitive_blocking_calls_in_handlers(tree, rel))
        errors.extend(_check_write_only_control_bindings(tree, rel))
    return errors


def audit_repository(root: Path) -> list[str]:
    """Run all static UX/Flet/Import/HelpLinker AST checks across the repository."""
    errors = _audit_gui_files(root)
    errors.extend(_check_help_linker_anchors(root))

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
            errors.extend(_check_e2e_keyboard_type(tree, rel))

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
