"""Domain services module."""

from notebooklm.services.consolidation import ConsolidationService
from notebooklm.services.event_hub import EventHub, PipelineEvent
from notebooklm.services.policy import EthicalCrawlingPolicy
from notebooklm.services.rag_service import (
    CitationTracker,
    PromptBuilder,
    RAGPipelineService,
)
from notebooklm.services.validation import PreflightValidator, ValidationResult
from notebooklm.services.vector_search import VectorSearchEngine, default_embedding_generator

__all__ = [
    "CitationTracker",
    "ConsolidationService",
    "EthicalCrawlingPolicy",
    "EventHub",
    "PipelineEvent",
    "PreflightValidator",
    "PromptBuilder",
    "RAGPipelineService",
    "ValidationResult",
    "VectorSearchEngine",
    "default_embedding_generator",
]
