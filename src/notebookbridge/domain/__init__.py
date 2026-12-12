"""Core domain models, aggregates, value objects, and domain exceptions."""

from notebookbridge.domain.exceptions import (
    ConsolidationError,
    ContentLossBlockedError,
    DomainError,
    StateError,
    ValidationError,
)
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    GatedRegistrationProfile,
    Notebook,
    SourceDocument,
    TopicCluster,
)
from notebookbridge.domain.state import (
    IngestionState,
    StateEntry,
    StateRepository,
)
from notebookbridge.domain.target import TargetProvider

__all__ = [
    "ConsolidatedSource",
    "ConsolidationError",
    "ContentHash",
    "ContentLossBlockedError",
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
