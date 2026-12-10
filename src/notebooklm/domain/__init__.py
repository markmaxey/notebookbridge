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
from notebooklm.domain.vector import (
    DocumentChunk,
    SearchResult,
    VectorEmbedding,
    VectorStoreProtocol,
)

__all__ = [
    "ConsolidatedSource",
    "ConsolidationError",
    "ContentHash",
    "ContextMetadata",
    "DocumentChunk",
    "DomainError",
    "GatedRegistrationProfile",
    "IngestionState",
    "Notebook",
    "SearchResult",
    "SourceDocument",
    "StateEntry",
    "StateError",
    "StateRepository",
    "ValidationError",
    "VectorEmbedding",
    "VectorStoreProtocol",
]
