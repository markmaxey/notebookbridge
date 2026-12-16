"""GUI Documentation & Help Linker."""

import re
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
        HelpTopic.SETTINGS_TOOLS: ("USE_CASES_GUI.md", "settings-tools"),
        "SETUP_GATED_AUTH": ("USER_GUIDE.md", "gated-auth"),
        "STATE_STORAGE": ("USER_GUIDE.md", "state-storage"),
        "SYNC_ERRORS": ("USER_GUIDE.md", "troubleshooting-sync"),
        "OBSIDIAN_EXPORT": ("USER_GUIDE.md", "obsidian-vault-export"),
        "PREFLIGHT_HEALTH": ("USER_GUIDE.md", "preflight-health-checks"),
        "UC1_IMPORT_EXPORT": ("USE_CASES_GUI.md", "uc1-import-export"),
        "UC2_COMPACT": ("USE_CASES_GUI.md", "uc2-compact"),
        "UC3_MERGE": ("USE_CASES_GUI.md", "uc3-merge"),
        "SETTINGS_TOOLS": ("USE_CASES_GUI.md", "settings-tools"),
        "import-process-export": ("USE_CASES_GUI.md", "uc1-import-export"),
        "compact-a-notebook": ("USE_CASES_GUI.md", "uc2-compact"),
        "merge-notebooks": ("USE_CASES_GUI.md", "uc3-merge"),
        "settings-tools": ("USE_CASES_GUI.md", "settings-tools"),
        "Import, Process & Export": ("USE_CASES_GUI.md", "uc1-import-export"),
        "Compact a Notebook": ("USE_CASES_GUI.md", "uc2-compact"),
        "Merge Notebooks": ("USE_CASES_GUI.md", "uc3-merge"),
        "Settings & Tools": ("USE_CASES_GUI.md", "settings-tools"),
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
        "SETUP_GATED_AUTH": "gated-auth",
        "STATE_STORAGE": "state-storage",
        "SYNC_ERRORS": "troubleshooting-sync",
        "OBSIDIAN_EXPORT": "obsidian-vault-export",
        "PREFLIGHT_HEALTH": "preflight-health-checks",
        "UC1_IMPORT_EXPORT": "uc1-import-export",
        "UC2_COMPACT": "uc2-compact",
        "UC3_MERGE": "uc3-merge",
        "SETTINGS_TOOLS": "settings-tools",
        "import-process-export": "uc1-import-export",
        "compact-a-notebook": "uc2-compact",
        "merge-notebooks": "uc3-merge",
        "settings-tools": "settings-tools",
        "Import, Process & Export": "uc1-import-export",
        "Compact a Notebook": "uc2-compact",
        "Merge Notebooks": "uc3-merge",
        "Settings & Tools": "settings-tools",
    }

    def __init__(
        self,
        docs_dir: Path | str | None = None,
        browser_opener: Callable[[str], bool] | None = None,
    ) -> None:
        self.docs_dir = Path(docs_dir) if docs_dir else Path("docs")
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
        """Return file URL with anchor tag for specified topic."""
        doc_filename, anchor = self._resolve_target(topic)
        doc_path = self.docs_dir / doc_filename
        return f"{doc_path.as_posix()}#{anchor}"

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
                if not lines[lookahead].strip():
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
