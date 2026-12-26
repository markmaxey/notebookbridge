"""Custom in-app mixed files & folders browser dialog (Feature 46.1).

Replaces separate OS FilePicker dropdown actions on Screen 1 of Add & Sync Sources
with an in-app Flet 1.1.4 AlertDialog supporting simultaneous file + folder selection,
cross-navigation persistence, quick shortcuts, drive/root switching, editable path bar,
filename filtering, Show hidden files toggle, cancellable async recursive folder counts
capped at 500+, Include subfolders toggle, expandable Preview included files list, and
a two-tier bottom summary counter.
"""

from __future__ import annotations

import os
import stat
import string
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.gui.theme import (
    SPACING_M,
    SPACING_S,
    SPACING_XS,
    SemanticPalette,
    get_semantic_palette,
    with_semantics,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

__all__ = [
    "MAX_COUNT_CAP",
    "MAX_PREVIEW_FILES",
    "SUPPORTED_EXTENSIONS",
    "BrowserSelectionState",
    "FolderCountResult",
    "MixedFilesystemBrowserDialog",
    "count_folder_async",
    "count_folder_sync",
    "get_quick_shortcuts",
    "is_hidden_entry",
    "list_available_roots",
]

MAX_COUNT_CAP = 500
MAX_PREVIEW_FILES = 100
FILE_ATTRIBUTE_HIDDEN = 0x00000002

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".md",
        ".markdown",
        ".txt",
        ".pdf",
        ".docx",
        ".pptx",
        ".xlsx",
        ".html",
        ".htm",
        ".csv",
        ".json",
        ".mp3",
        ".wav",
        ".m4a",
        ".mp4",
        ".rtf",
        ".epub",
    }
)


@dataclass
class BrowserSelectionState:
    """Persistent mixed selection and navigation state for MixedFilesystemBrowserDialog."""

    selected_files: set[Path] = field(default_factory=set)
    selected_folders: set[Path] = field(default_factory=set)
    include_subfolders: bool = True
    show_hidden: bool = False
    filter_text: str = ""
    current_dir: Path = field(default_factory=Path.home)


@dataclass(frozen=True)
class FolderCountResult:
    """Outcome of a bounded recursive folder count."""

    supported_count: int
    subfolder_count: int
    capped: bool
    preview_files: tuple[Path, ...]
    generation: int
    unreadable_count: int = 0

    def badge_label(self) -> str:
        """Return plain-English inline badge text for this folder count."""
        file_label = f"{MAX_COUNT_CAP}+" if self.capped else str(self.supported_count)
        sub_label = "subfolder" if self.subfolder_count == 1 else "subfolders"
        return f"{file_label} supported files - {self.subfolder_count} {sub_label}"


def _normalize_path(path: Path) -> Path:
    """Normalize *path* safely without crashing on broken symlinks or long Windows paths."""
    try:
        return path.expanduser().resolve(strict=False)
    except (OSError, ValueError):
        return path


def is_hidden_entry(path: Path) -> bool:
    """Return True if *path* is a dotfile or has Windows FILE_ATTRIBUTE_HIDDEN."""
    if path.name.startswith("."):
        return True
    try:
        st = path.lstat()
        attrs = int(getattr(st, "st_file_attributes", 0) or 0)
        return bool(attrs & FILE_ATTRIBUTE_HIDDEN)
    except (OSError, ValueError):
        return False


def list_available_roots() -> list[Path]:
    """Return accessible drive letters on Windows or '/' on POSIX systems."""
    if sys.platform == "win32":
        roots: list[Path] = []
        for letter in string.ascii_uppercase:
            candidate = Path(f"{letter}:\\")
            try:
                if candidate.exists():
                    roots.append(candidate)
            except (OSError, ValueError):
                continue
        return roots or [Path("C:\\")]
    return [Path("/")]


def get_quick_shortcuts(home: Path | None = None) -> list[tuple[str, Path]]:
    """Return Home, Desktop, Documents, and Downloads quick shortcut targets."""
    base = _normalize_path(home if home is not None else Path.home())
    return [
        ("Home", base),
        ("Desktop", base / "Desktop"),
        ("Documents", base / "Documents"),
        ("Downloads", base / "Downloads"),
    ]


def _is_supported_file(path: Path, supported_extensions: frozenset[str]) -> bool:
    return path.suffix.lower() in supported_extensions


def count_folder_sync(  # noqa: C901, PLR0912, PLR0913
    folder: Path,
    *,
    include_subfolders: bool = True,
    show_hidden: bool = False,
    cancel_event: threading.Event | None = None,
    generation: int = 0,
    cap: int = MAX_COUNT_CAP,
    supported_extensions: frozenset[str] = SUPPORTED_EXTENSIONS,
    max_preview: int = MAX_PREVIEW_FILES,
) -> FolderCountResult:
    """Count supported files and subfolders up to *cap* using os.scandir safely."""
    supported_count = 0
    subfolder_count = 0
    unreadable_count = 0
    capped = False
    preview: list[Path] = []

    stack: list[Path] = [folder]
    while stack:
        if cancel_event is not None and cancel_event.is_set():
            break
        current = stack.pop()
        try:
            with os.scandir(current) as iterator:
                entries = list(iterator)
        except (OSError, ValueError):
            unreadable_count += 1
            continue

        entries.sort(key=lambda e: e.name.lower())
        for entry in entries:
            if cancel_event is not None and cancel_event.is_set():
                break
            entry_path = Path(entry.path)
            if not show_hidden and is_hidden_entry(entry_path):
                continue

            try:
                is_link = entry.is_symlink()
                lstat_result = entry.stat(follow_symlinks=False)
                is_dir_entry = stat.S_ISDIR(lstat_result.st_mode)
                is_file_entry = stat.S_ISREG(lstat_result.st_mode)
                if is_link and not is_dir_entry and not is_file_entry:
                    # Broken or dangling symlink: exclude safely from counts
                    continue
                if is_link:
                    # Avoid infinite recursion and broken targets
                    if not entry_path.exists():
                        continue
                    continue
            except (OSError, ValueError):
                unreadable_count += 1
                continue

            if is_dir_entry:
                if include_subfolders:
                    subfolder_count += 1
                    stack.append(entry_path)
                continue

            if is_file_entry and _is_supported_file(entry_path, supported_extensions):
                supported_count += 1
                if len(preview) < max_preview:
                    preview.append(entry_path)
                if supported_count >= cap:
                    capped = True
                    stack.clear()
                    break

    return FolderCountResult(
        supported_count=supported_count,
        subfolder_count=subfolder_count,
        capped=capped,
        preview_files=tuple(preview),
        generation=generation,
        unreadable_count=unreadable_count,
    )


def count_folder_async(  # noqa: PLR0913
    folder: Path,
    *,
    include_subfolders: bool = True,
    show_hidden: bool = False,
    cancel_event: threading.Event | None = None,
    generation: int = 0,
    cap: int = MAX_COUNT_CAP,
    supported_extensions: frozenset[str] = SUPPORTED_EXTENSIONS,
    on_complete: Callable[[Path, FolderCountResult], object] | None = None,
) -> threading.Thread:
    """Run bounded recursive folder counting on a daemon thread with cancellation."""
    token = cancel_event if cancel_event is not None else threading.Event()

    def _worker() -> None:
        result = count_folder_sync(
            folder,
            include_subfolders=include_subfolders,
            show_hidden=show_hidden,
            cancel_event=token,
            generation=generation,
            cap=cap,
            supported_extensions=supported_extensions,
        )
        if token.is_set():
            return
        if on_complete is not None:
            on_complete(folder, result)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return thread


class MixedFilesystemBrowserDialog:
    """In-app Flet 1.1.4 AlertDialog for simultaneous multi-selection of files and folders."""

    def __init__(  # noqa: PLR0913
        self,
        *,
        start_dir: Path | None = None,
        page: ft.Page | None = None,
        palette: SemanticPalette | None = None,
        on_confirm: Callable[[list[Path]], None] | None = None,
        roots: Iterable[Path] | None = None,
        shortcuts: Iterable[tuple[str, Path]] | None = None,
        supported_extensions: frozenset[str] = SUPPORTED_EXTENSIONS,
        run_async: bool = True,
    ) -> None:
        self._page = page
        self._palette = palette if palette is not None else get_semantic_palette(is_dark=False)
        self._on_confirm = on_confirm
        self._supported_extensions = supported_extensions
        self._run_async = run_async

        initial_dir = _normalize_path(start_dir if start_dir is not None else Path.home())
        self.state = BrowserSelectionState(current_dir=initial_dir)
        self._roots: list[Path] = list(roots) if roots is not None else list_available_roots()
        self._shortcuts: list[tuple[str, Path]] = (
            list(shortcuts) if shortcuts is not None else get_quick_shortcuts()
        )

        # Async folder counting state with cancellation + generation ID stale guard
        self._folder_counts: dict[Path, FolderCountResult] = {}
        self._folder_tokens: dict[Path, tuple[int, threading.Event]] = {}
        self._next_generation: int = 1
        self._inline_error: str = ""
        self._lock = threading.RLock()

        # Controls
        self._path_field = ft.TextField(
            label="Path",
            value=str(self.state.current_dir),
            expand=True,
            dense=True,
            on_submit=lambda _e: self.navigate_to(self._path_field.value or ""),
        )
        self._go_btn = ft.IconButton(
            icon=ft.Icons.ARROW_FORWARD,
            tooltip="Open path",
            on_click=lambda _e: self.navigate_to(self._path_field.value or ""),
        )
        self._root_dd = ft.Dropdown(
            label="Root",
            width=120,
            dense=True,
            options=[ft.dropdown.Option(key=str(r), text=str(r)) for r in self._roots],
            value=str(self._roots[0]) if self._roots else None,
            on_select=lambda e: self.switch_root(
                str(getattr(getattr(e, "control", None), "value", "") or "")
            ),
        )
        self._error_text = ft.Text(
            "",
            size=12,
            color=self._palette.error,
            visible=False,
        )
        self._filter_field = ft.TextField(
            label="Filter filenames",
            hint_text="Type to filter entries in this folder",
            dense=True,
            expand=True,
            on_change=lambda e: self.set_filter_text(
                str(getattr(getattr(e, "control", None), "value", "") or "")
            ),
        )
        self._hidden_switch = ft.Switch(
            label="Show hidden files",
            value=False,
            on_change=lambda e: self.set_show_hidden(
                bool(getattr(getattr(e, "control", None), "value", False))
            ),
        )
        self._subfolders_switch = ft.Switch(
            label="Include subfolders",
            value=True,
            on_change=lambda e: self.set_include_subfolders(
                bool(getattr(getattr(e, "control", None), "value", True))
            ),
        )
        self._entry_list = ft.ListView(
            spacing=2,
            height=260,
            expand=False,
        )
        self._preview_tile = ft.ExpansionTile(
            title=ft.Text("Preview included files", size=13, weight=ft.FontWeight.W_600),
            expanded=False,
            controls=[],
        )
        self._summary_text = ft.Text(
            "",
            size=12,
            weight=ft.FontWeight.W_600,
        )
        self._add_btn = ft.FilledButton(
            content="Add Selected",
            icon=ft.Icons.ADD,
            disabled=True,
            on_click=lambda _e: self.confirm(),
        )
        self._cancel_btn = ft.TextButton(
            content="Cancel",
            on_click=lambda _e: self.cancel(),
        )
        self._dialog: ft.AlertDialog = self._build_dialog()
        self._refresh_entries()
        self._refresh_summary()

    # --- Public Properties & API ---

    @property
    def dialog(self) -> ft.AlertDialog:
        """Underlying Flet AlertDialog control."""
        return self._dialog

    @property
    def inline_error(self) -> str:
        """Current plain-English inline error string (empty if none)."""
        return self._inline_error

    @property
    def summary_text(self) -> str:
        """Current two-tier bottom summary counter text."""
        return str(self._summary_text.value or "")

    @property
    def folder_counts(self) -> dict[Path, FolderCountResult]:
        """Snapshot of resolved folder count results."""
        with self._lock:
            return dict(self._folder_counts)

    def open(self) -> None:
        """Open the modal dialog on the attached Flet page."""
        if self._page is None:
            return
        open_fn = getattr(self._page, "open", None)
        if callable(open_fn):
            open_fn(self._dialog)
        else:
            show_fn = getattr(self._page, "show_dialog", None)
            if callable(show_fn):
                show_fn(self._dialog)

    def cancel(self) -> None:
        """Cancel all in-flight folder counts and close the dialog without confirming."""
        self.cancel_all_counts()
        self._close_dialog()

    def confirm(self) -> list[Path]:
        """Cancel pending counts, close dialog, and emit combined sorted selection."""
        self.cancel_all_counts()
        selected = sorted(
            [*self.state.selected_files, *self.state.selected_folders],
            key=lambda p: str(p).lower(),
        )
        self._close_dialog()
        if self._on_confirm is not None:
            self._on_confirm(selected)
        return selected

    def switch_root(self, root_path: str | Path) -> bool:
        """Switch to a drive or root directory while preserving existing selections."""
        if not str(root_path).strip():
            return False
        return self.navigate_to(root_path)

    def activate_shortcut(self, name: str) -> bool:
        """Navigate to a named quick shortcut (Home, Desktop, Documents, Downloads)."""
        target_name = name.lower().strip()
        for label, path in self._shortcuts:
            if label.lower() == target_name:
                return self.navigate_to(path)
        self._set_error(f"Shortcut not available: {name}.")
        return False

    def navigate_to(self, raw_path: str | Path) -> bool:  # noqa: PLR0911
        """Navigate to *raw_path*; show plain-English inline error if missing or unreadable."""
        text = str(raw_path).strip()
        if not text:
            self._set_error("Please enter a valid folder path.")
            return False

        target = _normalize_path(Path(text))
        try:
            exists = target.exists()
        except PermissionError:
            self._set_error(f"Permission denied: cannot open this folder ({text}).")
            return False
        except (OSError, ValueError):
            self._set_error(f"Folder could not be accessed: {text}.")
            return False

        if not exists:
            self._set_error(f"Folder does not exist: {text}.")
            return False

        try:
            is_dir = target.is_dir()
        except PermissionError:
            self._set_error(f"Permission denied: cannot open this folder ({text}).")
            return False
        except (OSError, ValueError):
            self._set_error(f"Folder could not be accessed: {text}.")
            return False

        if not is_dir:
            self._set_error(f"Path is not a folder: {text}.")
            return False

        try:
            with os.scandir(target):
                pass
        except PermissionError:
            self._set_error(f"Permission denied: cannot open this folder ({text}).")
            return False
        except (OSError, ValueError):
            self._set_error(f"Folder could not be read: {text}.")
            return False

        self.state.current_dir = target
        self._path_field.value = str(target)
        self._clear_error()
        self._refresh_entries()
        self._apply_mounted_update(self._path_field)
        self._apply_mounted_update(self._entry_list)
        return True

    def set_filter_text(self, text: str) -> None:
        """Apply live case-insensitive substring filter without clearing selections."""
        self.state.filter_text = text
        self._filter_field.value = text
        self._refresh_entries()
        self._apply_mounted_update(self._entry_list)

    def set_show_hidden(self, show: bool) -> None:  # noqa: FBT001
        """Toggle visibility of dotfiles and hidden OS entries."""
        self.state.show_hidden = bool(show)
        self._hidden_switch.value = self.state.show_hidden
        self._refresh_entries()
        self._apply_mounted_update(self._entry_list)

    def set_include_subfolders(self, include: bool) -> None:  # noqa: FBT001
        """Toggle recursive subfolder inclusion and recompute counts for all checked folders."""
        self.state.include_subfolders = bool(include)
        self._subfolders_switch.value = self.state.include_subfolders
        for folder in list(self.state.selected_folders):
            self._start_folder_count(folder)
        self._refresh_entries()
        self._refresh_preview()
        self._refresh_summary()
        self._apply_mounted_update(self._entry_list)
        self._apply_mounted_update(self._preview_tile)
        self._apply_mounted_update(self._summary_text)

    def toggle_file(self, path: Path, *, checked: bool | None = None) -> None:
        """Toggle or set selection state of an individual file."""
        norm = _normalize_path(path)
        should_check = checked if checked is not None else norm not in self.state.selected_files
        if should_check:
            self.state.selected_files.add(norm)
        else:
            self.state.selected_files.discard(norm)
        self._refresh_entries()
        self._refresh_preview()
        self._refresh_summary()
        self._apply_mounted_update(self._entry_list)
        self._apply_mounted_update(self._preview_tile)
        self._apply_mounted_update(self._summary_text)
        self._apply_mounted_update(self._add_btn)

    def toggle_folder(self, path: Path, *, checked: bool | None = None) -> None:
        """Toggle or set selection state of a folder and start/cancel its count."""
        norm = _normalize_path(path)
        should_check = checked if checked is not None else norm not in self.state.selected_folders
        if should_check:
            self.state.selected_folders.add(norm)
            self._start_folder_count(norm)
        else:
            self.state.selected_folders.discard(norm)
            self._cancel_folder_count(norm)
            with self._lock:
                self._folder_counts.pop(norm, None)
        self._refresh_entries()
        self._refresh_preview()
        self._refresh_summary()
        self._apply_mounted_update(self._entry_list)
        self._apply_mounted_update(self._preview_tile)
        self._apply_mounted_update(self._summary_text)
        self._apply_mounted_update(self._add_btn)

    def visible_entries(self) -> list[Path]:
        """Return sorted directory entries visible under active filter & hidden-file toggle."""
        needle = self.state.filter_text.lower().strip()
        dirs: list[Path] = []
        files: list[Path] = []
        try:
            with os.scandir(self.state.current_dir) as iterator:
                raw_entries = list(iterator)
        except (OSError, ValueError):
            return []

        for entry in raw_entries:
            p = _normalize_path(Path(entry.path))
            if not self.state.show_hidden and is_hidden_entry(p):
                continue
            if needle and needle not in entry.name.lower():
                continue
            try:
                is_dir_entry = entry.is_dir(follow_symlinks=False)
            except (OSError, ValueError):
                is_dir_entry = False
            if is_dir_entry:
                dirs.append(p)
            else:
                files.append(p)

        dirs.sort(key=lambda p: p.name.lower())
        files.sort(key=lambda p: p.name.lower())
        return [*dirs, *files]

    def preview_included_files(self) -> list[Path]:
        """Return resolved candidate files matching current selections and Include subfolders."""
        seen: set[Path] = set()
        result: list[Path] = []
        for f in sorted(self.state.selected_files, key=lambda p: str(p).lower()):
            if f not in seen:
                seen.add(f)
                result.append(f)
        with self._lock:
            counts = dict(self._folder_counts)
        for folder in sorted(self.state.selected_folders, key=lambda p: str(p).lower()):
            res = counts.get(folder)
            if res is None:
                continue
            for pf in res.preview_files:
                norm_pf = _normalize_path(pf)
                if norm_pf not in seen:
                    seen.add(norm_pf)
                    result.append(norm_pf)
        return result

    def handle_count_result(self, folder: Path, result: FolderCountResult) -> bool:
        """Apply a folder count result only if its generation token is still current."""
        norm = _normalize_path(folder)
        with self._lock:
            token_pair = self._folder_tokens.get(norm)
            if token_pair is None:
                return False
            current_gen, cancel_event = token_pair
            if cancel_event.is_set() or result.generation != current_gen:
                return False
            if norm not in self.state.selected_folders:
                return False
            self._folder_counts[norm] = result
            self._refresh_entries()
            self._refresh_preview()
            self._refresh_summary()
        self._apply_mounted_update(self._entry_list)
        self._apply_mounted_update(self._preview_tile)
        self._apply_mounted_update(self._summary_text)
        return True

    def cancel_all_counts(self) -> None:
        """Cancel every in-flight folder count worker."""
        with self._lock:
            for _gen, token in self._folder_tokens.values():
                token.set()
            self._folder_tokens.clear()

    # --- Internal Helpers ---

    def _cancel_folder_count(self, folder: Path) -> None:
        with self._lock:
            pair = self._folder_tokens.pop(folder, None)
            if pair is not None:
                pair[1].set()

    def _start_folder_count(self, folder: Path) -> None:
        self._cancel_folder_count(folder)
        cancel_event = threading.Event()
        with self._lock:
            gen = self._next_generation
            self._next_generation += 1
            self._folder_tokens[folder] = (gen, cancel_event)

        if self._run_async:
            count_folder_async(
                folder,
                include_subfolders=self.state.include_subfolders,
                show_hidden=self.state.show_hidden,
                cancel_event=cancel_event,
                generation=gen,
                supported_extensions=self._supported_extensions,
                on_complete=self.handle_count_result,
            )
        else:
            res = count_folder_sync(
                folder,
                include_subfolders=self.state.include_subfolders,
                show_hidden=self.state.show_hidden,
                cancel_event=cancel_event,
                generation=gen,
                supported_extensions=self._supported_extensions,
            )
            self.handle_count_result(folder, res)

    def _set_error(self, message: str) -> None:
        self._inline_error = message
        self._error_text.value = message
        self._error_text.visible = True
        self._apply_mounted_update(self._error_text)

    def _clear_error(self) -> None:
        self._inline_error = ""
        self._error_text.value = ""
        self._error_text.visible = False
        self._apply_mounted_update(self._error_text)

    def _refresh_entries(self) -> None:
        entries = self.visible_entries()
        with self._lock:
            counts = dict(self._folder_counts)
            in_flight = set(self._folder_tokens.keys())

        rows: list[ft.Control] = []
        for entry in entries:
            try:
                is_dir_entry = entry.is_dir() and not (entry.is_symlink() and not entry.exists())
            except (OSError, ValueError):
                is_dir_entry = False

            if is_dir_entry:
                checked = entry in self.state.selected_folders
                badge_text = ""
                if checked:
                    res = counts.get(entry)
                    if res is not None:
                        badge_text = res.badge_label()
                    elif entry in in_flight:
                        badge_text = "Counting..."
                checkbox = with_semantics(
                    f"Select folder {entry.name}",
                    ft.Checkbox(
                        value=checked,
                        on_change=lambda e, p=entry: self.toggle_folder(
                            p,
                            checked=bool(getattr(getattr(e, "control", None), "value", False)),
                        ),
                    ),
                )
                label_row: list[ft.Control] = [
                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18),
                    ft.Text(entry.name, size=13, expand=True),
                ]
                if badge_text:
                    label_row.append(
                        ft.Text(
                            badge_text,
                            size=11,
                            color=self._palette.on_surface_variant,
                        )
                    )
                open_target = with_semantics(
                    f"Open folder {entry.name}",
                    ft.Container(
                        content=ft.Row(controls=label_row, spacing=SPACING_S),
                        expand=True,
                        ink=True,
                        on_click=lambda _e, p=entry: self.navigate_to(p),
                    ),
                )
                rows.append(
                    ft.Row(
                        controls=[checkbox, open_target],
                        spacing=SPACING_XS,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )
                )
            else:
                checked = entry in self.state.selected_files
                checkbox = with_semantics(
                    f"Select file {entry.name}",
                    ft.Checkbox(
                        value=checked,
                        on_change=lambda e, p=entry: self.toggle_file(
                            p,
                            checked=bool(getattr(getattr(e, "control", None), "value", False)),
                        ),
                    ),
                )
                rows.append(
                    ft.Row(
                        controls=[
                            checkbox,
                            ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=16),
                            ft.Text(entry.name, size=13, expand=True),
                        ],
                        spacing=SPACING_S,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    )
                )

        if not rows:
            rows.append(
                ft.Text(
                    "No matching items in this folder.",
                    size=12,
                    color=self._palette.on_surface_variant,
                )
            )
        self._entry_list.controls = rows

    def _refresh_preview(self) -> None:
        files = self.preview_included_files()
        if not files:
            self._preview_tile.controls = [
                ft.Text(
                    "No files selected yet.",
                    size=12,
                    color=self._palette.on_surface_variant,
                )
            ]
            return
        preview_rows: list[ft.Control] = [
            ft.Text(str(f), size=11, color=self._palette.on_surface_variant)
            for f in files[:MAX_PREVIEW_FILES]
        ]
        if len(files) > MAX_PREVIEW_FILES:
            preview_rows.append(
                ft.Text(
                    f"...and {len(files) - MAX_PREVIEW_FILES} more file(s).",
                    size=11,
                    color=self._palette.on_surface_variant,
                )
            )
        self._preview_tile.controls = preview_rows

    def _refresh_summary(self) -> None:
        num_files = len(self.state.selected_files)
        num_folders = len(self.state.selected_folders)
        with self._lock:
            counts = dict(self._folder_counts)

        total_files = num_files
        any_capped = False
        for folder in self.state.selected_folders:
            res = counts.get(folder)
            if res is not None:
                total_files += res.supported_count
                if res.capped:
                    any_capped = True

        file_word = "file" if num_files == 1 else "files"
        folder_word = "folder" if num_folders == 1 else "folders"
        total_label = f"{MAX_COUNT_CAP}+" if any_capped else str(total_files)
        self._summary_text.value = (
            f"{num_files} {file_word}, {num_folders} {folder_word} selected -- "
            f"{total_label} total files to import"
        )
        self._add_btn.disabled = (num_files + num_folders) == 0

    def _build_dialog(self) -> ft.AlertDialog:
        shortcut_buttons: list[ft.Control] = [
            with_semantics(
                f"Shortcut {label}",
                ft.OutlinedButton(
                    content=label,
                    on_click=lambda _e, n=label: self.activate_shortcut(n),
                ),
            )
            for label, _path in self._shortcuts
        ]
        nav_row = ft.Row(
            controls=[
                with_semantics("Drive or root switcher", self._root_dd),
                with_semantics("Path bar", self._path_field),
                with_semantics("Open typed path", self._go_btn),
            ],
            spacing=SPACING_S,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        filter_row = ft.Row(
            controls=[
                with_semantics("Filename filter", self._filter_field),
                with_semantics("Show hidden files", self._hidden_switch),
            ],
            spacing=SPACING_S,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        options_row = ft.Row(
            controls=[
                with_semantics("Include subfolders", self._subfolders_switch),
            ],
            spacing=SPACING_S,
        )
        body = ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(controls=shortcut_buttons, spacing=SPACING_XS, wrap=True),
                    nav_row,
                    self._error_text,
                    filter_row,
                    ft.Container(
                        content=self._entry_list,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        border_radius=6,
                        padding=SPACING_XS,
                    ),
                    options_row,
                    with_semantics("Preview included files", self._preview_tile),
                    self._summary_text,
                ],
                spacing=SPACING_S,
                scroll=ft.ScrollMode.AUTO,
            ),
            width=720,
            padding=SPACING_M,
        )
        return ft.AlertDialog(
            modal=True,
            title=ft.Text("Select Files & Folders"),
            content=body,
            actions=[
                with_semantics("Cancel browser", self._cancel_btn),
                with_semantics("Add Selected items", self._add_btn),
            ],
        )

    def _close_dialog(self) -> None:
        self._dialog.open = False
        close_fn = getattr(self._page, "close", None)
        if callable(close_fn):
            close_fn(self._dialog)
        else:
            self._apply_mounted_update(self._page)

    @staticmethod
    def _apply_mounted_update(control: Any) -> None:  # noqa: ANN401
        if control is None:
            return
        try:
            page = control.page
        except RuntimeError:
            return
        if page is not None:
            control.update()
