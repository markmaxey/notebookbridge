"""Domain-specific exception hierarchy for NotebookLM."""


class DomainError(Exception):
    """Base exception for all domain-level errors in the NotebookLM package."""


class ValidationError(DomainError):
    """Raised when domain object validation fails (e.g. invalid PII email syntax)."""


class ContentLossBlockedError(ValidationError):
    """Raised when document pruning would lose un-duplicated unique named entities or key facts."""

    def __init__(self, message: str, audit_report: object = None) -> None:
        super().__init__(message)
        self.audit_report = audit_report


class ConsolidationError(DomainError):
    """Raised when document consolidation operations encounter errors."""


class StateError(DomainError):
    """Raised when domain state tracking or state transitions fail."""
