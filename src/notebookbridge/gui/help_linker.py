"""GUI Documentation & Help Linker."""

import webbrowser
from collections.abc import Callable
from enum import Enum, auto
from pathlib import Path
from typing import ClassVar


class HelpTopic(Enum):
    """Supported help topic codes for GUI context sensitivity."""

    SETUP_GATED_AUTH = auto()
    STATE_STORAGE = auto()
    SYNC_ERRORS = auto()
    OBSIDIAN_EXPORT = auto()
    PREFLIGHT_HEALTH = auto()


class HelpLinker:
    """Linker mapping GUI interface elements and help codes to documentation."""

    TOPIC_ANCHORS: ClassVar[dict[HelpTopic | str, str]] = {
        HelpTopic.SETUP_GATED_AUTH: "gated-auth",
        HelpTopic.STATE_STORAGE: "state-storage",
        HelpTopic.SYNC_ERRORS: "troubleshooting-sync",
        HelpTopic.OBSIDIAN_EXPORT: "obsidian-vault-export",
        HelpTopic.PREFLIGHT_HEALTH: "preflight-health-checks",
        "SETUP_GATED_AUTH": "gated-auth",
        "STATE_STORAGE": "state-storage",
        "SYNC_ERRORS": "troubleshooting-sync",
        "OBSIDIAN_EXPORT": "obsidian-vault-export",
        "PREFLIGHT_HEALTH": "preflight-health-checks",
    }

    def __init__(
        self,
        docs_dir: Path | str | None = None,
        browser_opener: Callable[[str], bool] | None = None,
    ) -> None:
        self.docs_dir = Path(docs_dir) if docs_dir else Path("docs")
        self.user_guide_path = self.docs_dir / "USER_GUIDE.md"
        self._browser_opener = browser_opener or webbrowser.open

    def _resolve_anchor(self, topic: HelpTopic | str) -> str:
        if isinstance(topic, HelpTopic):
            return self.TOPIC_ANCHORS.get(topic, topic.name.lower().replace("_", "-"))
        if topic in self.TOPIC_ANCHORS:
            return self.TOPIC_ANCHORS[topic]
        try:
            enum_val = HelpTopic[topic.upper()]
            return self.TOPIC_ANCHORS.get(enum_val, topic.lower().replace("_", "-"))
        except KeyError:
            return topic.lower().replace("_", "-")

    def get_documentation_url(self, topic: HelpTopic | str) -> str:
        """Return file URL with anchor tag for specified topic."""
        anchor = self._resolve_anchor(topic)
        return f"{self.user_guide_path.as_posix()}#{anchor}"

    def get_help_markdown(self, topic: HelpTopic | str) -> str:
        """Extract markdown section text for help modal display."""
        anchor = self._resolve_anchor(topic)
        if not self.user_guide_path.exists():
            return f"# Help: {anchor}\n\nDocumentation file not found at {self.user_guide_path}."

        try:
            content = self.user_guide_path.read_text(encoding="utf-8")
        except OSError as exc:
            return f"# Help: {anchor}\n\nError reading documentation file: {exc}"

        lines = content.splitlines()
        extracted: list[str] = []
        in_target_section = False
        anchor_tokens = set(anchor.replace("-", " ").split())

        for line in lines:
            if line.startswith("#"):
                header_text = line.lstrip("#").strip().lower()
                if any(token in header_text for token in anchor_tokens):
                    in_target_section = True
                    extracted.append(line)
                    continue
                if in_target_section:
                    break
            elif in_target_section:
                extracted.append(line)

        if extracted:
            return "\n".join(extracted)

        return f"# Help: {anchor}\n\nNo detailed documentation section found for topic '{topic}'."

    def open_help_in_browser(self, topic: HelpTopic | str) -> bool:
        """Launch web browser pointing to help topic anchor."""
        url = self.get_documentation_url(topic)
        result = self._browser_opener(url)
        return True if result is None else bool(result)
