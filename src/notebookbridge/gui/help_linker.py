"""GUI Documentation & Help Linker."""

import html
import re
import sys
import tempfile
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from typing import ClassVar

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STANDALONE_ANCHOR_RE = re.compile(
    r"""^\s*<a\s+[^>]*id\s*=\s*["'][^"']+["'][^>]*>\s*</a>\s*$""",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _HeadingInfo:
    line_idx: int
    level: int
    raw_lower: str
    slug: str
    tokens: frozenset[str]


def _slugify_heading(text: str) -> str:
    cleaned = _HTML_TAG_RE.sub("", text).replace("`", "").strip().lower()
    return re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")


def _tokenize_text(text: str) -> frozenset[str]:
    cleaned = _HTML_TAG_RE.sub(" ", text).replace("`", " ").lower()
    return frozenset(re.findall(r"[a-z0-9]+", cleaned))


class HelpTopic(Enum):
    """Supported help topic codes for GUI context sensitivity."""

    SETUP_GATED_AUTH = auto()
    STATE_STORAGE = auto()
    SYNC_ERRORS = auto()
    OBSIDIAN_EXPORT = auto()
    PREFLIGHT_HEALTH = auto()
    UC1_IMPORT_EXPORT = auto()
    UC2_COMPACT = auto()
    UC3_MERGE = auto()
    SETTINGS_TOOLS = auto()
    ADD_SYNC_SOURCES = auto()
    UPDATE_NOTEBOOK = auto()
    SOURCE_LIBRARY = auto()
    COMPACT_NOTEBOOK = auto()
    MERGE_NOTEBOOKS = auto()
    GETTING_STARTED = auto()
    STEP_1_SOURCES = auto()
    STEP_2_COMPACT = auto()
    STEP_3_DESTINATIONS = auto()
    TRANSCRIPTION_NOTICES = auto()
    HEALTH_CHECK = auto()
    BUG_REPORT = auto()
    TARGET_IMPORT_EXPORT = auto()
    TARGET_NOTEBOOKLM = auto()
    TARGET_OBSIDIAN = auto()
    TARGET_ANYTHINGLLM = auto()
    TARGET_LOCAL_RAG = auto()


class HelpLinker:
    """Linker mapping GUI interface elements and help codes to documentation."""

    TOPIC_TARGETS: ClassVar[dict[HelpTopic | str, tuple[str, str]]] = {
        HelpTopic.SETUP_GATED_AUTH: ("USER_GUIDE.md", "gated-auth"),
        HelpTopic.STATE_STORAGE: ("USER_GUIDE.md", "state-storage"),
        HelpTopic.SYNC_ERRORS: ("USER_GUIDE.md", "troubleshooting-sync"),
        HelpTopic.OBSIDIAN_EXPORT: ("USER_GUIDE.md", "obsidian-vault-export"),
        HelpTopic.PREFLIGHT_HEALTH: ("USER_GUIDE.md", "preflight-health-checks"),
        HelpTopic.UC1_IMPORT_EXPORT: ("USE_CASES_GUI.md", "uc1-import-export"),
        HelpTopic.UC2_COMPACT: ("USE_CASES_GUI.md", "uc2-compact"),
        HelpTopic.UC3_MERGE: ("USE_CASES_GUI.md", "uc3-merge"),
        HelpTopic.SETTINGS_TOOLS: ("HELP_GUI.md", "settings-tools"),
        HelpTopic.ADD_SYNC_SOURCES: ("HELP_GUI.md", "add-sync-sources"),
        HelpTopic.UPDATE_NOTEBOOK: ("USE_CASES_GUI.md", "update-notebook"),
        HelpTopic.SOURCE_LIBRARY: ("HELP_GUI.md", "source-library"),
        HelpTopic.COMPACT_NOTEBOOK: ("HELP_GUI.md", "compact-notebook"),
        HelpTopic.MERGE_NOTEBOOKS: ("HELP_GUI.md", "merge-notebooks"),
        HelpTopic.GETTING_STARTED: ("HELP_GUI.md", "getting-started"),
        HelpTopic.STEP_1_SOURCES: ("HELP_GUI.md", "step-1-choose-sources"),
        HelpTopic.STEP_2_COMPACT: ("HELP_GUI.md", "step-2-clean-compact-inspect"),
        HelpTopic.STEP_3_DESTINATIONS: ("HELP_GUI.md", "step-3-choose-destinations-sync"),
        HelpTopic.TRANSCRIPTION_NOTICES: ("HELP_GUI.md", "transcription-notices"),
        HelpTopic.HEALTH_CHECK: ("USER_GUIDE.md", "health-check"),
        HelpTopic.BUG_REPORT: ("USER_GUIDE.md", "bug-report"),
        HelpTopic.TARGET_IMPORT_EXPORT: ("TARGET_IMPORT_EXPORT_GUIDE.md", "target-import-export"),
        HelpTopic.TARGET_NOTEBOOKLM: ("TARGET_IMPORT_EXPORT_GUIDE.md", "google-notebooklm"),
        HelpTopic.TARGET_OBSIDIAN: ("TARGET_IMPORT_EXPORT_GUIDE.md", "obsidian"),
        HelpTopic.TARGET_ANYTHINGLLM: ("TARGET_IMPORT_EXPORT_GUIDE.md", "anythingllm"),
        HelpTopic.TARGET_LOCAL_RAG: ("TARGET_IMPORT_EXPORT_GUIDE.md", "local-rag"),
        "SETUP_GATED_AUTH": ("USER_GUIDE.md", "gated-auth"),
        "STATE_STORAGE": ("USER_GUIDE.md", "state-storage"),
        "SYNC_ERRORS": ("USER_GUIDE.md", "troubleshooting-sync"),
        "OBSIDIAN_EXPORT": ("USER_GUIDE.md", "obsidian-vault-export"),
        "PREFLIGHT_HEALTH": ("USER_GUIDE.md", "preflight-health-checks"),
        "UC1_IMPORT_EXPORT": ("USE_CASES_GUI.md", "uc1-import-export"),
        "UC2_COMPACT": ("USE_CASES_GUI.md", "uc2-compact"),
        "UC3_MERGE": ("USE_CASES_GUI.md", "uc3-merge"),
        "SETTINGS_TOOLS": ("HELP_GUI.md", "settings-tools"),
        "ADD_SYNC_SOURCES": ("HELP_GUI.md", "add-sync-sources"),
        "UPDATE_NOTEBOOK": ("USE_CASES_GUI.md", "update-notebook"),
        "SOURCE_LIBRARY": ("HELP_GUI.md", "source-library"),
        "COMPACT_NOTEBOOK": ("HELP_GUI.md", "compact-notebook"),
        "MERGE_NOTEBOOKS": ("HELP_GUI.md", "merge-notebooks"),
        "GETTING_STARTED": ("HELP_GUI.md", "getting-started"),
        "STEP_1_SOURCES": ("HELP_GUI.md", "step-1-choose-sources"),
        "STEP_2_COMPACT": ("HELP_GUI.md", "step-2-clean-compact-inspect"),
        "STEP_3_DESTINATIONS": ("HELP_GUI.md", "step-3-choose-destinations-sync"),
        "TRANSCRIPTION_NOTICES": ("HELP_GUI.md", "transcription-notices"),
        "getting-started": ("HELP_GUI.md", "getting-started"),
        "step-1-choose-sources": ("HELP_GUI.md", "step-1-choose-sources"),
        "step-2-clean-compact-inspect": ("HELP_GUI.md", "step-2-clean-compact-inspect"),
        "step-3-choose-destinations-sync": ("HELP_GUI.md", "step-3-choose-destinations-sync"),
        "transcription-notices": ("HELP_GUI.md", "transcription-notices"),
        "HEALTH_CHECK": ("USER_GUIDE.md", "health-check"),
        "BUG_REPORT": ("USER_GUIDE.md", "bug-report"),
        "TARGET_IMPORT_EXPORT": ("TARGET_IMPORT_EXPORT_GUIDE.md", "target-import-export"),
        "TARGET_NOTEBOOKLM": ("TARGET_IMPORT_EXPORT_GUIDE.md", "google-notebooklm"),
        "TARGET_OBSIDIAN": ("TARGET_IMPORT_EXPORT_GUIDE.md", "obsidian"),
        "TARGET_ANYTHINGLLM": ("TARGET_IMPORT_EXPORT_GUIDE.md", "anythingllm"),
        "TARGET_LOCAL_RAG": ("TARGET_IMPORT_EXPORT_GUIDE.md", "local-rag"),
        "import-process-export": ("USE_CASES_GUI.md", "uc1-import-export"),
        "compact-a-notebook": ("USE_CASES_GUI.md", "uc2-compact"),
        "merge-notebooks": ("HELP_GUI.md", "merge-notebooks"),
        "settings-tools": ("HELP_GUI.md", "settings-tools"),
        "add-sync-sources": ("HELP_GUI.md", "add-sync-sources"),
        "update-notebook": ("USE_CASES_GUI.md", "update-notebook"),
        "source-library": ("HELP_GUI.md", "source-library"),
        "compact-notebook": ("HELP_GUI.md", "compact-notebook"),
        "health-check": ("USER_GUIDE.md", "health-check"),
        "bug-report": ("USER_GUIDE.md", "bug-report"),
        "target-import-export": ("TARGET_IMPORT_EXPORT_GUIDE.md", "target-import-export"),
        "target-notebooklm": ("TARGET_IMPORT_EXPORT_GUIDE.md", "google-notebooklm"),
        "target-obsidian": ("TARGET_IMPORT_EXPORT_GUIDE.md", "obsidian"),
        "target-anythingllm": ("TARGET_IMPORT_EXPORT_GUIDE.md", "anythingllm"),
        "target-local-rag": ("TARGET_IMPORT_EXPORT_GUIDE.md", "local-rag"),
        "Import, Process & Export": ("USE_CASES_GUI.md", "uc1-import-export"),
        "Compact a Notebook": ("HELP_GUI.md", "compact-notebook"),
        "Merge Notebooks": ("HELP_GUI.md", "merge-notebooks"),
        "Settings & Tools": ("HELP_GUI.md", "settings-tools"),
        "Add & Sync Sources": ("HELP_GUI.md", "add-sync-sources"),
        "Update Notebook": ("USE_CASES_GUI.md", "update-notebook"),
        "Source Library": ("HELP_GUI.md", "source-library"),
        "Health Check": ("USER_GUIDE.md", "health-check"),
        "Bug Report": ("USER_GUIDE.md", "bug-report"),
        "Target Import & Export Guide": ("TARGET_IMPORT_EXPORT_GUIDE.md", "target-import-export"),
        "Google NotebookLM": ("TARGET_IMPORT_EXPORT_GUIDE.md", "google-notebooklm"),
        "Obsidian": ("TARGET_IMPORT_EXPORT_GUIDE.md", "obsidian"),
        "AnythingLLM": ("TARGET_IMPORT_EXPORT_GUIDE.md", "anythingllm"),
        "Local RAG": ("TARGET_IMPORT_EXPORT_GUIDE.md", "local-rag"),
        "LocalRAG": ("TARGET_IMPORT_EXPORT_GUIDE.md", "local-rag"),
    }

    TOPIC_ANCHORS: ClassVar[dict[HelpTopic | str, str]] = {
        HelpTopic.SETUP_GATED_AUTH: "gated-auth",
        HelpTopic.STATE_STORAGE: "state-storage",
        HelpTopic.SYNC_ERRORS: "troubleshooting-sync",
        HelpTopic.OBSIDIAN_EXPORT: "obsidian-vault-export",
        HelpTopic.PREFLIGHT_HEALTH: "preflight-health-checks",
        HelpTopic.UC1_IMPORT_EXPORT: "uc1-import-export",
        HelpTopic.UC2_COMPACT: "uc2-compact",
        HelpTopic.UC3_MERGE: "uc3-merge",
        HelpTopic.SETTINGS_TOOLS: "settings-tools",
        HelpTopic.ADD_SYNC_SOURCES: "add-sync-sources",
        HelpTopic.UPDATE_NOTEBOOK: "update-notebook",
        HelpTopic.SOURCE_LIBRARY: "source-library",
        HelpTopic.COMPACT_NOTEBOOK: "compact-notebook",
        HelpTopic.MERGE_NOTEBOOKS: "merge-notebooks",
        HelpTopic.HEALTH_CHECK: "health-check",
        HelpTopic.BUG_REPORT: "bug-report",
        HelpTopic.TARGET_IMPORT_EXPORT: "target-import-export",
        HelpTopic.TARGET_NOTEBOOKLM: "google-notebooklm",
        HelpTopic.TARGET_OBSIDIAN: "obsidian",
        HelpTopic.TARGET_ANYTHINGLLM: "anythingllm",
        HelpTopic.TARGET_LOCAL_RAG: "local-rag",
        "SETUP_GATED_AUTH": "gated-auth",
        "STATE_STORAGE": "state-storage",
        "SYNC_ERRORS": "troubleshooting-sync",
        "OBSIDIAN_EXPORT": "obsidian-vault-export",
        "PREFLIGHT_HEALTH": "preflight-health-checks",
        "UC1_IMPORT_EXPORT": "uc1-import-export",
        "UC2_COMPACT": "uc2-compact",
        "UC3_MERGE": "uc3-merge",
        "SETTINGS_TOOLS": "settings-tools",
        "ADD_SYNC_SOURCES": "add-sync-sources",
        "UPDATE_NOTEBOOK": "update-notebook",
        "SOURCE_LIBRARY": "source-library",
        "COMPACT_NOTEBOOK": "compact-notebook",
        "MERGE_NOTEBOOKS": "merge-notebooks",
        "HEALTH_CHECK": "health-check",
        "BUG_REPORT": "bug-report",
        "TARGET_IMPORT_EXPORT": "target-import-export",
        "TARGET_NOTEBOOKLM": "google-notebooklm",
        "TARGET_OBSIDIAN": "obsidian",
        "TARGET_ANYTHINGLLM": "anythingllm",
        "TARGET_LOCAL_RAG": "local-rag",
        "import-process-export": "uc1-import-export",
        "compact-a-notebook": "uc2-compact",
        "merge-notebooks": "merge-notebooks",
        "settings-tools": "settings-tools",
        "add-sync-sources": "add-sync-sources",
        "update-notebook": "update-notebook",
        "source-library": "source-library",
        "compact-notebook": "compact-notebook",
        "health-check": "health-check",
        "bug-report": "bug-report",
        "target-import-export": "target-import-export",
        "target-notebooklm": "google-notebooklm",
        "target-obsidian": "obsidian",
        "target-anythingllm": "anythingllm",
        "target-local-rag": "local-rag",
        "Import, Process & Export": "uc1-import-export",
        "Compact a Notebook": "uc2-compact",
        "Merge Notebooks": "uc3-merge",
        "Settings & Tools": "settings-tools",
        "Add & Sync Sources": "add-sync-sources",
        "Update Notebook": "update-notebook",
        "Source Library": "source-library",
        "Health Check": "health-check",
        "Bug Report": "bug-report",
        "Target Import & Export Guide": "target-import-export",
        "Google NotebookLM": "google-notebooklm",
        "Obsidian": "obsidian",
        "AnythingLLM": "anythingllm",
        "Local RAG": "local-rag",
        "LocalRAG": "local-rag",
    }

    def __init__(
        self,
        docs_dir: Path | str | None = None,
        browser_opener: Callable[[str], bool] | None = None,
    ) -> None:
        if docs_dir:
            self.docs_dir = Path(docs_dir)
        else:
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass and (Path(meipass) / "docs").is_dir():
                self.docs_dir = Path(meipass) / "docs"
            else:
                repo_docs = Path(__file__).resolve().parents[3] / "docs"
                self.docs_dir = repo_docs if repo_docs.is_dir() else Path("docs")
        self.user_guide_path = self.docs_dir / "USER_GUIDE.md"
        self._browser_opener = browser_opener or webbrowser.open

    def _resolve_target(self, topic: HelpTopic | str) -> tuple[str, str]:
        if isinstance(topic, HelpTopic):
            return self.TOPIC_TARGETS.get(
                topic, ("USER_GUIDE.md", topic.name.lower().replace("_", "-"))
            )
        if topic in self.TOPIC_TARGETS:
            return self.TOPIC_TARGETS[topic]
        try:
            enum_val = HelpTopic[topic.upper()]
            return self.TOPIC_TARGETS.get(
                enum_val, ("USER_GUIDE.md", topic.lower().replace("_", "-"))
            )
        except KeyError:
            return "USER_GUIDE.md", topic.lower().replace("_", "-")

    def _resolve_anchor(self, topic: HelpTopic | str) -> str:
        return self._resolve_target(topic)[1]

    def get_documentation_url(self, topic: HelpTopic | str) -> str:
        """Return file URL with anchor tag (or GitHub HTTPS fallback) for specified topic."""
        doc_filename, anchor = self._resolve_target(topic)
        doc_path = self.docs_dir / doc_filename
        if self.docs_dir.exists():
            return f"{doc_path.resolve().as_uri()}#{anchor}"
        return (
            f"https://github.com/markmaxey/notebookbridge/blob/master/docs/{doc_filename}#{anchor}"
        )

    @staticmethod
    def _scan_headings(lines: list[str]) -> list[_HeadingInfo]:
        headings: list[_HeadingInfo] = []
        in_code_block = False
        for idx, line in enumerate(lines):
            if line.strip().startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue
            match = _HEADING_RE.match(line)
            if match:
                level = len(match.group(1))
                text = match.group(2)
                headings.append(
                    _HeadingInfo(
                        line_idx=idx,
                        level=level,
                        raw_lower=_HTML_TAG_RE.sub("", text).strip().lower(),
                        slug=_slugify_heading(text),
                        tokens=_tokenize_text(text),
                    )
                )
        return headings

    @staticmethod
    def _find_explicit_anchor(
        lines: list[str],
        heading_by_line: dict[int, _HeadingInfo],
        anchor: str,
    ) -> tuple[int, int] | None:
        anchor_pattern = re.compile(
            rf"""<a\s+[^>]*id\s*=\s*["']{re.escape(anchor)}["']""",
            re.IGNORECASE,
        )
        in_code_block = False
        for idx, line in enumerate(lines):
            if line.strip().startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block or not anchor_pattern.search(line):
                continue
            if idx in heading_by_line:
                return idx, heading_by_line[idx].level
            for lookahead in range(idx + 1, len(lines)):
                candidate = lines[lookahead].strip()
                if not candidate or _STANDALONE_ANCHOR_RE.match(candidate):
                    continue
                if lookahead in heading_by_line:
                    return lookahead, heading_by_line[lookahead].level
                return lookahead, 6
            return idx, 6
        return None

    @classmethod
    def _find_target_section(
        cls,
        lines: list[str],
        headings: list[_HeadingInfo],
        anchor: str,
    ) -> tuple[int, int] | None:
        heading_by_line = {heading.line_idx: heading for heading in headings}
        explicit_match = cls._find_explicit_anchor(lines, heading_by_line, anchor)
        if explicit_match is not None:
            return explicit_match

        anchor_slug = _slugify_heading(anchor)
        anchor_tokens = _tokenize_text(anchor)

        matchers: list[Callable[[_HeadingInfo], bool]] = [
            lambda heading: heading.slug == anchor_slug,
        ]
        if anchor_tokens:
            matchers.append(lambda heading: anchor_tokens <= heading.tokens)
            matchers.append(
                lambda heading: any(
                    token in heading.tokens or token in heading.raw_lower for token in anchor_tokens
                )
            )

        for matcher in matchers:
            for heading in headings:
                if matcher(heading):
                    return heading.line_idx, heading.level

        return None

    def get_help_markdown(self, topic: HelpTopic | str) -> str:
        """Extract markdown section text for help modal display."""
        doc_filename, anchor = self._resolve_target(topic)
        doc_path = self.docs_dir / doc_filename
        if not doc_path.exists():
            return f"# Help: {anchor}\n\nDocumentation file not found at {doc_path}."

        try:
            content = doc_path.read_text(encoding="utf-8")
        except OSError as exc:
            return f"# Help: {anchor}\n\nError reading documentation file: {exc}"

        lines = content.splitlines()
        headings = self._scan_headings(lines)
        target = self._find_target_section(lines, headings, anchor)
        if target is None:
            return (
                f"# Help: {anchor}\n\nNo detailed documentation section found for topic '{topic}'."
            )

        start_idx, matched_level = target
        heading_by_line = {heading.line_idx: heading for heading in headings}
        extracted: list[str] = [lines[start_idx]]
        for idx in range(start_idx + 1, len(lines)):
            heading = heading_by_line.get(idx)
            if heading is not None and heading.level <= matched_level:
                break
            extracted.append(lines[idx])

        while len(extracted) > 1 and (
            not extracted[-1].strip() or _STANDALONE_ANCHOR_RE.match(extracted[-1])
        ):
            extracted.pop()

        return "\n".join(extracted).rstrip()

    def open_help_in_browser(self, topic: HelpTopic | str) -> bool:
        """Launch web browser pointing to help topic anchor."""
        url = self.get_documentation_url(topic)
        result = self._browser_opener(url)
        return True if result is None else bool(result)

    def open_topic(self, topic: HelpTopic | str) -> bool:
        """Render local HTML viewer with matching anchor target and open in browser cleanly."""
        doc_filename, anchor = self._resolve_target(topic)
        doc_path = self.docs_dir / doc_filename

        if doc_path.is_file():
            try:
                markdown_content = self.get_help_markdown(topic)
                slug_anchor = _slugify_heading(anchor)
                escaped_anchor = html.escape(anchor, quote=True)
                escaped_slug_anchor = html.escape(slug_anchor, quote=True)
                escaped_content = html.escape(markdown_content)
                font_stack = (
                    "-apple-system, BlinkMacSystemFont, 'Segoe UI', "
                    "Roboto, Helvetica, Arial, sans-serif"
                )
                html_body = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>NotebookBridge Help - {escaped_anchor}</title>
  <style>
    body {{ font-family: {font_stack}; margin: 2rem; line-height: 1.6; color: #24292f; }}
    pre {{ background: #f6f8fa; padding: 1rem; border-radius: 6px; white-space: pre-wrap; }}
    h1, h2, h3 {{ border-bottom: 1px solid #d0d7de; padding-bottom: 0.3em; }}
  </style>
</head>
<body>
  <div id="{escaped_anchor}">
    <div id="{escaped_slug_anchor}">
      <pre>{escaped_content}</pre>
    </div>
  </div>
</body>
</html>
"""
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    suffix=".html",
                    prefix=f"notebookbridge_help_{slug_anchor or 'topic'}_",
                    delete=False,
                ) as tmp_file:
                    tmp_file.write(html_body)
                    viewer_path = Path(tmp_file.name)
                viewer_uri = viewer_path.resolve().as_uri()
                result = self._browser_opener(viewer_uri)
                return True if result is None else bool(result)
            except Exception:  # noqa: BLE001
                res = self._browser_opener(doc_path.resolve().as_uri())
                return True if res is None else bool(res)

        fallback_url = (
            f"https://github.com/markmaxey/notebookbridge/blob/master/docs/{doc_filename}#{anchor}"
        )
        result = self._browser_opener(fallback_url)
        return True if result is None else bool(result)
