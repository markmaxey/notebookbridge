"""Core domain models, aggregates, value objects, and domain exceptions."""

from notebooklm.domain.exceptions import (
    ConsolidationError,
    DomainError,
    StateError,
    ValidationError,
)
from notebooklm.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    GatedRegistrationProfile,
    Notebook,
    SourceDocument,
)

__all__ = [
    "ConsolidatedSource",
    "ConsolidationError",
    "ContentHash",
    "ContextMetadata",
    "DomainError",
    "GatedRegistrationProfile",
    "Notebook",
    "SourceDocument",
    "StateError",
    "ValidationError",
]
