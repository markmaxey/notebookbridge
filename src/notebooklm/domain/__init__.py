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
from notebooklm.domain.state import (
    IngestionState,
    StateEntry,
    StateRepository,
)

__all__ = [
    "ConsolidatedSource",
    "ConsolidationError",
    "ContentHash",
    "ContextMetadata",
    "DomainError",
    "GatedRegistrationProfile",
    "IngestionState",
    "Notebook",
    "SourceDocument",
    "StateEntry",
    "StateError",
    "StateRepository",
    "ValidationError",
]
