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
    TopicCluster,
)
from notebooklm.domain.state import (
    IngestionState,
    StateEntry,
    StateRepository,
)
from notebooklm.domain.target import TargetProvider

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
    "TargetProvider",
    "TopicCluster",
    "ValidationError",
]
