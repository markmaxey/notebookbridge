"""Content diff analyzer service for section-level and unified diff delta computation."""

from __future__ import annotations

import difflib
import re
from typing import TYPE_CHECKING

from notebookbridge.domain.exceptions import ConsolidationError, ValidationError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.watchlist import (
    ContentDelta,
    SectionDiff,
    SourceChangeStatus,
)
from notebookbridge.services.consolidation import ConsolidationService

if TYPE_CHECKING:
    from collections.abc import Sequence

HEADING_REGEX = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


class ContentDiffAnalyzer:
    """Computes section-level and unified diff deltas between document snapshots."""

    def __init__(self, max_diff_lines: int = 10_000) -> None:
        """Initialize the diff analyzer with a CPU line-count ceiling.

        Args:
            max_diff_lines: Maximum lines to diff before truncating. Must be > 0.

        Raises:
            ValidationError: If max_diff_lines is <= 0.
        """
        if max_diff_lines <= 0:
            msg = f"max_diff_lines must be greater than zero, got {max_diff_lines}"
            raise ValidationError(msg)
        self.max_diff_lines = max_diff_lines

    def _truncate_lines(self, text: str) -> str:
        """Truncate payload text to max_diff_lines lines."""
        lines = text.splitlines(keepends=True)
        if len(lines) > self.max_diff_lines:
            return "".join(lines[: self.max_diff_lines])
        return text

    @staticmethod
    def _parse_sections(text: str) -> dict[str, str]:
        """Parse Markdown content into an ordered mapping of section heading to body text.

        Handles duplicate headings and root/preamble text cleanly.
        """
        sections: dict[str, str] = {}
        heading_counts: dict[str, int] = {}
        current_heading = "(root)"
        current_lines: list[str] = []

        def commit_section() -> None:
            body = "\n".join(current_lines).strip()
            if current_heading != "(root)" or body:
                count = heading_counts.get(current_heading, 0) + 1
                key = current_heading if count == 1 else f"{current_heading} ({count})"
                while key in sections:
                    count += 1
                    key = f"{current_heading} ({count})"
                heading_counts[current_heading] = count
                sections[key] = body

        fence_char: str | None = None
        fence_len = 0
        for line in text.splitlines():
            stripped = line.lstrip()
            fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
            if fence_match:
                marker, rest = fence_match.group(1), fence_match.group(2)
                if fence_char is None:
                    # CommonMark §4.5: backtick fence info strings cannot contain backticks.
                    if marker[0] == "`" and "`" in rest:
                        current_lines.append(line)
                        continue
                    fence_char = marker[0]
                    fence_len = len(marker)
                elif marker[0] == fence_char and len(marker) >= fence_len and not rest.strip():
                    fence_char = None
                    fence_len = 0
                current_lines.append(line)
                continue
            match = None if fence_char is not None else HEADING_REGEX.match(line)
            if match:
                commit_section()
                current_heading = match.group(2).strip()
                current_lines = []
            else:
                current_lines.append(line)

        commit_section()
        return sections

    def compute_delta(
        self,
        entry_id: str,
        target_uri: str,
        title: str,
        baseline_text: str | None,
        current_text: str,
    ) -> ContentDelta:
        """Compute section-level diff and unified diff between snapshots.

        Args:
            entry_id: Identifier of the monitored watchlist entry.
            target_uri: Source location or URL of the document.
            title: Title of the document.
            baseline_text: Previous content snapshot, or None if newly discovered.
            current_text: Freshly retrieved content.

        Returns:
            ContentDelta aggregate representing all detected changes.
        """
        current_text = self._truncate_lines(current_text)

        # Baseline is None: new source registration
        if baseline_text is None:
            current_sections = self._parse_sections(current_text)
            if not current_sections:
                current_sections = {"(root)": current_text.strip()}

            added_sections = tuple(
                SectionDiff(
                    change_type="added",
                    heading=h,
                    previous_text="",
                    current_text=body,
                )
                for h, body in current_sections.items()
            )

            diff_lines = list(
                difflib.unified_diff(
                    [],
                    current_text.splitlines(keepends=True),
                    fromfile="/dev/null",
                    tofile=f"b/{entry_id}",
                )
            )
            unified_diff = "".join(diff_lines)

            return ContentDelta(
                entry_id=entry_id,
                target_uri=target_uri,
                title=title,
                change_status=SourceChangeStatus.NEW,
                added_sections=added_sections,
                modified_sections=(),
                removed_sections=(),
                unified_diff=unified_diff,
            )

        baseline_text = self._truncate_lines(baseline_text)

        # Content is completely unchanged
        if baseline_text == current_text:
            return ContentDelta(
                entry_id=entry_id,
                target_uri=target_uri,
                title=title,
                change_status=SourceChangeStatus.UNCHANGED,
                added_sections=(),
                modified_sections=(),
                removed_sections=(),
                unified_diff="",
            )

        # Content has modifications
        baseline_sections = self._parse_sections(baseline_text)
        current_sections = self._parse_sections(current_text)

        added_sections = tuple(
            SectionDiff(
                change_type="added",
                heading=h,
                previous_text="",
                current_text=body,
            )
            for h, body in current_sections.items()
            if h not in baseline_sections
        )

        modified_sections = tuple(
            SectionDiff(
                change_type="modified",
                heading=h,
                previous_text=baseline_sections[h],
                current_text=body,
            )
            for h, body in current_sections.items()
            if h in baseline_sections and body != baseline_sections[h]
        )

        removed_sections = tuple(
            SectionDiff(
                change_type="removed",
                heading=h,
                previous_text=prev_body,
                current_text="",
            )
            for h, prev_body in baseline_sections.items()
            if h not in current_sections
        )

        diff_lines = list(
            difflib.unified_diff(
                baseline_text.splitlines(keepends=True),
                current_text.splitlines(keepends=True),
                fromfile=f"a/{entry_id}",
                tofile=f"b/{entry_id}",
            )
        )
        unified_diff = "".join(diff_lines)

        return ContentDelta(
            entry_id=entry_id,
            target_uri=target_uri,
            title=title,
            change_status=SourceChangeStatus.MODIFIED,
            added_sections=added_sections,
            modified_sections=modified_sections,
            removed_sections=removed_sections,
            unified_diff=unified_diff,
        )

    def _format_delta_document(self, delta: ContentDelta) -> SourceDocument:
        """Format a ContentDelta into a focused Markdown What's New SourceDocument."""
        lines: list[str] = [
            f"# What's New: {delta.title}",
            "",
            f"- **Source URI:** {delta.target_uri}",
            f"- **Change Status:** {delta.change_status.value}",
            "",
            "## Section Changes",
        ]

        if delta.added_sections:
            lines.append("### Added Sections")
            for sec in delta.added_sections:
                lines.append(f"- **{sec.heading}**")
                if sec.current_text:
                    lines.append(f"  {sec.current_text}")

        if delta.modified_sections:
            lines.append("### Modified Sections")
            for sec in delta.modified_sections:
                lines.append(f"- **{sec.heading}**")
                if sec.current_text:
                    lines.append(f"  {sec.current_text}")

        if delta.removed_sections:
            lines.append("### Removed Sections")
            lines.extend(f"- **{sec.heading}**" for sec in delta.removed_sections)

        if not (delta.added_sections or delta.modified_sections or delta.removed_sections):
            lines.append("- No structural section changes detected.")

        lines.append("")
        lines.append("## Unified Diff Excerpt")
        lines.append("```diff")
        lines.append(delta.unified_diff or "(No diff)")
        lines.append("```")

        content = "\n".join(lines)
        doc_id = f"delta_{delta.entry_id}"
        doc_title = f"What's New: {delta.title}"

        return SourceDocument(
            id=doc_id,
            title=doc_title,
            content=content,
            url=delta.target_uri,
            metadata=ContextMetadata(
                source_url=delta.target_uri,
                title=doc_title,
                resource_location=delta.target_uri,
            ),
        )

    def package_delta_bundles(
        self,
        deltas: Sequence[ContentDelta],
        *,
        notebook_name: str = "default",
        max_words: int = 500_000,
    ) -> list[ConsolidatedSource]:
        """Package changed content deltas into What's New consolidated source bundles.

        Args:
            deltas: Collection of computed ContentDelta objects.
            notebook_name: Target notebook name for bundle naming.
            max_words: Word count threshold per consolidated bundle.

        Returns:
            List of ConsolidatedSource bundles with SHA-256 hashes.

        Raises:
            ConsolidationError: If max_words is <= 0.
        """
        if max_words <= 0:
            msg = f"max_words must be greater than zero, got {max_words}"
            raise ConsolidationError(msg)

        changed_deltas = [d for d in deltas if d.has_changes]
        if not changed_deltas:
            return []

        documents = [self._format_delta_document(d) for d in changed_deltas]
        effective_notebook_name = (
            notebook_name if "What's New" in notebook_name else f"{notebook_name} - What's New"
        )

        service = ConsolidationService(default_max_words=max_words)
        return service.consolidate(
            documents=documents,
            notebook_name=effective_notebook_name,
            max_words=max_words,
        )
