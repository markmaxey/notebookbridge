"""Domain services module."""

from notebooklm.services.benchmarks import BenchmarkResult, SystemBenchmarkRunner
from notebooklm.services.bundle_optimizer import BundleOptimizer
from notebooklm.services.consolidation import ConsolidationService
from notebooklm.services.deduplication_service import DeduplicationService
from notebooklm.services.event_hub import EventHub, PipelineEvent
from notebooklm.services.hardened_event_hub import HardenedEventHub
from notebooklm.services.metrics_service import SystemMetrics, SystemMetricsCollector
from notebooklm.services.policy import EthicalCrawlingPolicy
from notebooklm.services.rag_service import (
    CitationTracker,
    PromptBuilder,
    RAGPipelineService,
)
from notebooklm.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
    SubprocessGuardError,
    SubprocessTimeoutError,
)
from notebooklm.services.validation import PreflightValidator, ValidationResult
from notebooklm.services.vector_search import VectorSearchEngine, default_embedding_generator

__all__ = [
    "BenchmarkResult",
    "BundleOptimizer",
    "CitationTracker",
    "ConsolidationService",
    "DeduplicationService",
    "EthicalCrawlingPolicy",
    "EventHub",
    "HardenedEventHub",
    "PipelineEvent",
    "PreflightValidator",
    "PromptBuilder",
    "RAGPipelineService",
    "SubprocessExecutionError",
    "SubprocessGuard",
    "SubprocessGuardError",
    "SubprocessTimeoutError",
    "SystemBenchmarkRunner",
    "SystemMetrics",
    "SystemMetricsCollector",
    "ValidationResult",
    "VectorSearchEngine",
    "default_embedding_generator",
]
