"""Bookmark parser and non-technical visual setup wizard integration."""

import json
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

from bs4 import BeautifulSoup

from notebookbridge.gui.wizard import SetupWizardController, WizardConfiguration, WizardStep
from notebookbridge.services.validation import PreflightValidator


class VisualStep(Enum):
    """Steps for non-technical visual setup wizard flow."""

    WELCOME = auto()
    ACCOUNT_CREDENTIALS = auto()
    BOOKMARK_IMPORT = auto()
    STATE_STORAGE = auto()
    HEALTH_PREFLIGHT = auto()
    COMPLETE = auto()


@dataclass
class BookmarkItem:
    """Dataclass representing a parsed browser bookmark."""

    url: str
    title: str
    folder: str = "Bookmarks"


@dataclass
class BookmarkSelectionItem:
    """Dataclass representing an importable bookmark item with selection state."""

    id: str
    url: str
    title: str
    folder: str
    selected: bool = False


def _extract_html_folder_path(a_tag: object) -> str:
    """Walk ancestor <dl> elements to build slash-delimited <H3> folder hierarchy."""
    folder_parts: list[str] = []
    parent = getattr(a_tag, "parent", None)
    while parent is not None:
        if getattr(parent, "name", None) == "dl":
            h3_tag = parent.find_previous_sibling("h3")
            if h3_tag is None:
                prev_dt = parent.find_previous_sibling("dt")
                if prev_dt is not None:
                    h3_tag = prev_dt.find("h3", recursive=False) or prev_dt.find("h3")
                elif parent.parent is not None and getattr(parent.parent, "name", None) == "dt":
                    h3_tag = parent.parent.find("h3", recursive=False)
            if h3_tag is not None:
                text = h3_tag.get_text().strip()
                if text:
                    folder_parts.append(text)
        parent = getattr(parent, "parent", None)
    return "/".join(reversed(folder_parts)) if folder_parts else "Bookmarks"


def _next_json_folder(node_type: str, name: str, current_folder: str) -> str:
    """Compute next slash-delimited folder path for Chrome JSON traversal."""
    if node_type != "folder" or not name:
        return current_folder
    if not current_folder:
        return name
    if current_folder == name or current_folder.endswith(f"/{name}"):
        return current_folder
    return f"{current_folder}/{name}"


def _traverse_json_bookmarks(
    node: object,
    current_folder: str,
    bookmarks: list[dict[str, str]],
) -> None:
    """Recursively collect Chrome JSON bookmarks with slash-delimited folder paths."""
    if isinstance(node, dict):
        node_type = str(node.get("type", ""))
        name = str(node.get("name") or node.get("title") or "")
        url = str(node.get("url") or "").strip()

        valid_type = node_type in ("url", "")
        if url and valid_type and url.startswith(("http://", "https://", "ftp://")):
            title = name or url
            bookmarks.append({"url": url, "title": title, "folder": current_folder or "Bookmarks"})

        roots = node.get("roots")
        if isinstance(roots, dict):
            for root_key, root_val in roots.items():
                root_folder = (
                    (root_val.get("name") or root_key) if isinstance(root_val, dict) else root_key
                )
                _traverse_json_bookmarks(root_val, str(root_folder), bookmarks)

        children = node.get("children")
        if isinstance(children, list):
            next_folder = _next_json_folder(node_type, name, current_folder)
            for child in children:
                _traverse_json_bookmarks(child, next_folder, bookmarks)
    elif isinstance(node, list):
        for item in node:
            _traverse_json_bookmarks(item, current_folder, bookmarks)


class BookmarkImporter:
    """Parses Netscape HTML and Chrome JSON browser bookmark files."""

    def parse_html_bookmarks(self, content: str) -> list[dict[str, str]]:
        """Parse Netscape HTML format browser bookmark export (Chrome/Firefox/Safari).

        Args:
            content: Netscape HTML string.

        Returns:
            List of bookmark dicts with url, title, and folder.
        """
        if not content or not content.strip():
            return []

        soup = BeautifulSoup(content, "html.parser")
        bookmarks: list[dict[str, str]] = []

        for a_tag in soup.find_all("a"):
            raw_href = a_tag.get("href", "")
            href_str = raw_href if isinstance(raw_href, str) else ""
            url = href_str.strip()
            if not url or not url.startswith(("http://", "https://", "ftp://")):
                continue

            title = a_tag.get_text().strip() or url
            folder = _extract_html_folder_path(a_tag)
            bookmarks.append({"url": url, "title": title, "folder": folder})

        return bookmarks

    def parse_json_bookmarks(self, content: str) -> list[dict[str, str]]:
        """Parse Chrome JSON bookmark export files.

        Args:
            content: JSON string representing browser bookmarks.

        Returns:
            List of bookmark dicts with url, title, and folder.
        """
        if not content or not content.strip():
            return []

        try:
            data = json.loads(content)
        except (json.JSONDecodeError, RecursionError):
            return []

        bookmarks: list[dict[str, str]] = []
        _traverse_json_bookmarks(data, "", bookmarks)
        return bookmarks


@dataclass
class VisualWizardConfiguration(WizardConfiguration):
    """Extended wizard configuration output including imported bookmark queue."""

    imported_bookmarks: list[dict[str, str]] = field(default_factory=list)
    queued_urls: list[str] = field(default_factory=list)


class VisualSetupWizard(SetupWizardController):
    """Step-by-step visual setup wizard for non-technical users."""

    def __init__(self, validator: PreflightValidator | None = None) -> None:
        super().__init__(validator=validator)
        self.importer = BookmarkImporter()
        self.imported_bookmarks: list[dict[str, str]] = []
        self.queued_urls: list[str] = []
        self.current_visual_step: VisualStep = VisualStep.WELCOME
        self.last_validation_error: str = ""

        self._instructions: dict[VisualStep, str] = {
            VisualStep.WELCOME: (
                "Welcome to NotebookBridge! Click 'Next' to begin step-by-step installation."
            ),
            VisualStep.ACCOUNT_CREDENTIALS: (
                "Enter your primary account email address to connect NotebookBridge services."
            ),
            VisualStep.BOOKMARK_IMPORT: (
                "Import browser bookmarks (HTML or Chrome JSON) to populate your initial "
                "NotebookBridge processing queue."
            ),
            VisualStep.STATE_STORAGE: (
                "Choose the location on your computer where NotebookBridge "
                "state files will be saved."
            ),
            VisualStep.HEALTH_PREFLIGHT: (
                "System health preflight checks are verifying your setup environment."
            ),
            VisualStep.COMPLETE: (
                "Setup complete! Your NotebookBridge desktop environment is fully configured."
            ),
        }

    def get_step_instructions(self, step: VisualStep | None = None) -> str:
        """Get non-technical guidance text for the current or specified setup step.

        Args:
            step: Optional specific VisualStep. Defaults to current step.

        Returns:
            Instructional message string.
        """
        target_step = step or self.current_visual_step
        return self._instructions.get(target_step, "")

    def import_html_bookmarks(self, content: str) -> list[dict[str, str]]:
        """Parse and store bookmarks from Netscape HTML export string.

        Args:
            content: Netscape HTML text.

        Returns:
            List of parsed bookmark dicts.
        """
        parsed = self.importer.parse_html_bookmarks(content)
        self.imported_bookmarks.extend(parsed)
        return parsed

    def import_json_bookmarks(self, content: str) -> list[dict[str, str]]:
        """Parse and store bookmarks from Chrome JSON export string.

        Args:
            content: JSON string.

        Returns:
            List of parsed bookmark dicts.
        """
        parsed = self.importer.parse_json_bookmarks(content)
        self.imported_bookmarks.extend(parsed)
        return parsed

    def import_bookmarks_file(self, file_path: str | Path) -> list[dict[str, str]]:
        """Parse and store bookmarks from file path.

        Args:
            file_path: Path to bookmark file (.html or .json).

        Returns:
            List of parsed bookmark dicts.
        """
        path = Path(file_path)
        content = path.read_text(encoding="utf-8-sig")
        if path.suffix.lower() == ".json":
            return self.import_json_bookmarks(content)
        return self.import_html_bookmarks(content)

    def queue_imported_bookmarks(self) -> int:
        """Add all imported bookmark URLs to the NotebookBridge processing queue.

        Returns:
            Number of newly queued bookmark URLs.
        """
        count = 0
        for bm in self.imported_bookmarks:
            url = bm.get("url", "")
            if url and url not in self.queued_urls:
                self.queued_urls.append(url)
                count += 1
        return count

    _VISUAL_STEP_ORDER: tuple[VisualStep, ...] = (
        VisualStep.WELCOME,
        VisualStep.ACCOUNT_CREDENTIALS,
        VisualStep.BOOKMARK_IMPORT,
        VisualStep.STATE_STORAGE,
        VisualStep.HEALTH_PREFLIGHT,
        VisualStep.COMPLETE,
    )

    def sync_base_step(self) -> None:
        """Align SetupWizardController.current_step with current_visual_step."""
        mapping = {
            VisualStep.WELCOME: WizardStep.WELCOME,
            VisualStep.ACCOUNT_CREDENTIALS: WizardStep.ACCOUNT_CREDENTIALS,
            VisualStep.BOOKMARK_IMPORT: WizardStep.ACCOUNT_CREDENTIALS,
            VisualStep.STATE_STORAGE: WizardStep.STATE_STORAGE,
            VisualStep.HEALTH_PREFLIGHT: WizardStep.HEALTH_PREFLIGHT,
            VisualStep.COMPLETE: WizardStep.COMPLETE,
        }
        self.current_step = mapping[self.current_visual_step]

    def advance_visual_step(self) -> bool:
        """Advance to next visual setup step after validating current step.

        Returns:
            True if step advanced successfully, False otherwise.
        """
        self.sync_base_step()
        if self.current_visual_step != VisualStep.BOOKMARK_IMPORT and self.current_step in (
            WizardStep.ACCOUNT_CREDENTIALS,
            WizardStep.STATE_STORAGE,
            WizardStep.HEALTH_PREFLIGHT,
        ):
            valid, error_msg = self.validate_current_step()
            if not valid:
                self.last_validation_error = error_msg
                return False

        self.last_validation_error = ""
        curr_idx = self._VISUAL_STEP_ORDER.index(self.current_visual_step)
        if curr_idx < len(self._VISUAL_STEP_ORDER) - 1:
            next_idx = curr_idx + 1
            self.current_visual_step = self._VISUAL_STEP_ORDER[next_idx]
            self.sync_base_step()
            self.set_progress((next_idx / (len(self._VISUAL_STEP_ORDER) - 1)) * 100.0)
        return True

    def previous_visual_step(self) -> bool:
        """Move back to the previous visual setup step.

        Returns:
            True if moved backward, False if already at the first step.
        """
        curr_idx = self._VISUAL_STEP_ORDER.index(self.current_visual_step)
        if curr_idx <= 0:
            return False
        prev_idx = curr_idx - 1
        self.current_visual_step = self._VISUAL_STEP_ORDER[prev_idx]
        self.last_validation_error = ""
        self.sync_base_step()
        self.set_progress((prev_idx / (len(self._VISUAL_STEP_ORDER) - 1)) * 100.0)
        return True

    def complete_visual_setup(self) -> VisualWizardConfiguration:
        """Finalize visual wizard setup and return extended configuration.

        Returns:
            VisualWizardConfiguration object.
        """
        base_config = self.complete_setup()
        self.queue_imported_bookmarks()
        self.current_visual_step = VisualStep.COMPLETE

        return VisualWizardConfiguration(
            profile=base_config.profile,
            state_file_path=base_config.state_file_path,
            headless_browser=base_config.headless_browser,
            workspace_dir=base_config.workspace_dir,
            state_dir=base_config.state_dir,
            downloads_dir=base_config.downloads_dir,
            imported_bookmarks=self.imported_bookmarks,
            queued_urls=self.queued_urls,
        )


def _is_existing_file(source: str | Path) -> bool:
    """Safely check if source refers to an existing file without raising on invalid path strings."""
    if isinstance(source, Path):
        try:
            return source.is_file()
        except (OSError, ValueError):
            return False
    if isinstance(source, str):
        trimmed = source.strip()
        if trimmed.startswith(("<", "{", "[")) or "\n" in source:
            return False
        try:
            return Path(source).is_file()
        except (OSError, ValueError):
            return False
    return False


def load_bookmark_checklist(
    source: str | Path,
    *,
    importer: BookmarkImporter | None = None,
    default_selected: bool = False,
) -> list[BookmarkSelectionItem]:
    """Load bookmarks from a file path or raw HTML/JSON content into BookmarkSelectionItem list."""
    imp = importer or BookmarkImporter()
    raw_items: list[dict[str, str]] = []

    if _is_existing_file(source):
        path_candidate = Path(source)
        text = path_candidate.read_text(encoding="utf-8-sig")
        if path_candidate.suffix.lower() == ".json":
            raw_items = imp.parse_json_bookmarks(text)
        else:
            raw_items = imp.parse_html_bookmarks(text)
    elif isinstance(source, str):
        trimmed = source.strip()
        if trimmed.startswith(("{", "[")):
            raw_items = imp.parse_json_bookmarks(source)
        else:
            raw_items = imp.parse_html_bookmarks(source)

    checklist: list[BookmarkSelectionItem] = []
    for idx, item in enumerate(raw_items):
        item_id = f"bm_{idx + 1}"
        checklist.append(
            BookmarkSelectionItem(
                id=item_id,
                url=item.get("url", ""),
                title=item.get("title", "") or item.get("url", ""),
                folder=item.get("folder", "Bookmarks") or "Bookmarks",
                selected=default_selected,
            )
        )
    return checklist


def select_all_bookmarks(items: list[BookmarkSelectionItem]) -> list[BookmarkSelectionItem]:
    """Mark all bookmark items as selected."""
    for item in items:
        item.selected = True
    return items


def deselect_all_bookmarks(items: list[BookmarkSelectionItem]) -> list[BookmarkSelectionItem]:
    """Mark all bookmark items as unselected."""
    for item in items:
        item.selected = False
    return items


def toggle_folder(
    items: list[BookmarkSelectionItem],
    folder: str,
    *,
    selected: bool | None = None,
) -> list[BookmarkSelectionItem]:
    """Toggle or set selection state for all bookmarks in a folder and its descendants."""
    folder_items = [i for i in items if i.folder == folder or i.folder.startswith(f"{folder}/")]
    if not folder_items:
        return items

    target_state = not all(i.selected for i in folder_items) if selected is None else selected

    for item in folder_items:
        item.selected = target_state
    return items


def toggle_bookmark(
    items: list[BookmarkSelectionItem],
    bookmark_id: str,
    *,
    selected: bool | None = None,
) -> list[BookmarkSelectionItem]:
    """Toggle or set selection state for an individual bookmark by ID or URL."""
    for item in items:
        if bookmark_id in (item.id, item.url):
            item.selected = not item.selected if selected is None else selected
            break
    return items


def get_selected_bookmarks(items: list[BookmarkSelectionItem]) -> list[BookmarkSelectionItem]:
    """Return filtered list containing only currently selected bookmarks."""
    return [item for item in items if item.selected]
