"""Domain-specific exception hierarchy for NotebookLM."""

import re
from pathlib import Path


class DomainError(Exception):
    """Base exception for all domain-level errors in the NotebookLM package."""


class ValidationError(DomainError):
    """Raised when domain object validation fails (e.g. invalid PII email syntax)."""


class NotebookCapacityExceededError(ValidationError):
    """Raised when notebook capacity (slots or word limit) is exceeded."""


class ContentLossBlockedError(ValidationError):
    """Raised when document pruning would lose un-duplicated unique named entities or key facts."""

    def __init__(self, message: str, audit_report: object = None) -> None:
        super().__init__(message)
        self.audit_report = audit_report


class ConsolidationError(DomainError):
    """Raised when document consolidation operations encounter errors."""


class CompactionIntegrityError(ConsolidationError):
    """Raised when compaction verification detects content loss or metadata distortion."""


class MetadataAuditError(DomainError):
    """Raised when metadata audit fails or critical metadata fields are missing."""


class StateError(DomainError):
    """Raised when domain state tracking or state transitions fail."""


class InterfaceDriftError(DomainError):
    """Raised when all primary and fallback selectors fail due to upstream UI drift."""

    def __init__(
        self,
        action_key: str,
        attempted_selectors: list[str] | tuple[str, ...],
        dom_snapshot: str,
        timestamp: str | None = None,
    ) -> None:
        self.action_key = action_key
        self.attempted_selectors = list(attempted_selectors)
        self.dom_snapshot = self._scrub_snapshot(dom_snapshot)
        self.timestamp = timestamp or ""
        msg = (
            f"Interface drift detected for '{action_key}'. "
            f"Attempted {len(self.attempted_selectors)} selectors: {self.attempted_selectors}"
        )
        super().__init__(msg)

    @staticmethod
    def _scrub_snapshot(html: str) -> str:
        """Strip sensitive credentials, authorization tokens, and PII from DOM HTML."""
        # Mask email addresses
        scrubbed = re.sub(
            r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
            "[SCRUBBED_EMAIL]",
            html,
        )
        # Mask bearer tokens, query/attr token values, and long secret strings
        return re.sub(
            r"(bearer\s+[^\s\"'<>]+|token=[^\s&\"'<>]+|[a-zA-Z0-9_-]{32,})",
            "[SCRUBBED_TOKEN]",
            scrubbed,
            flags=re.IGNORECASE,
        )


class BrowserRuntimeMissingError(DomainError):
    """Raised when the managed Playwright browser runtime is missing."""

    def __init__(self, browsers_dir: Path, message: str | None = None) -> None:
        self.browsers_dir = browsers_dir
        msg = message or f"Managed browser runtime missing in {browsers_dir}"
        super().__init__(msg)


class NetworkError(DomainError):
    """Raised when a network operation or external download fails."""


class ParserError(DomainError):
    """Base exception for all document parser errors."""


class UnsupportedFormatError(ParserError):
    """Raised when an unsupported file format or extension is encountered."""


class LegacyDocumentFormatError(UnsupportedFormatError):
    """Raised when a legacy binary OLE2 Word (.doc) file is encountered."""

    def __init__(self, message: str | None = None) -> None:
        msg = message or (
            "This file uses the legacy Microsoft Word .doc format, which cannot be read "
            "directly. Open it in Word or LibreOffice and save a copy as .docx, then try again."
        )
        super().__init__(msg)


class DocumentCorruptedError(ParserError):
    """Raised when a document cannot be parsed due to corruption or syntax errors."""
