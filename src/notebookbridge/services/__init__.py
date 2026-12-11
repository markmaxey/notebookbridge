"""Domain services module."""

from notebookbridge.services.benchmarks import BenchmarkResult, SystemBenchmarkRunner
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.event_hub import EventHub, PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.metrics_service import SystemMetrics, SystemMetricsCollector
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    MultiNotebookConsolidationResult,
)
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.session_recovery import SessionCheckpoint, SessionRecoveryEngine
from notebookbridge.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
    SubprocessGuardError,
    SubprocessTimeoutError,
)
from notebookbridge.services.target_engine import TargetProviderRegistry
from notebookbridge.services.validation import PreflightValidator, ValidationResult
from notebookbridge.services.web_discovery import WebCandidateResource, WebResourceDiscoveryService

__all__ = [
    "BenchmarkResult",
    "BundleOptimizer",
    "CompactionResult",
    "ConsolidationMode",
    "ConsolidationService",
    "DeduplicationService",
    "EthicalCrawlingPolicy",
    "EventHub",
    "HardenedEventHub",
    "MultiNotebookConsolidationEngine",
    "MultiNotebookConsolidationResult",
    "PipelineEvent",
    "PreflightValidator",
    "RedundancyPruningService",
    "ResourceRecommendation",
    "ResourceRecommendationEngine",
    "SemanticClusteringEngine",
    "SessionCheckpoint",
    "SessionRecoveryEngine",
    "SingleNotebookCompactionEngine",
    "SourcePruningEngine",
    "SubprocessExecutionError",
    "SubprocessGuard",
    "SubprocessGuardError",
    "SubprocessTimeoutError",
    "SystemBenchmarkRunner",
    "SystemMetrics",
    "SystemMetricsCollector",
    "TargetProviderRegistry",
    "ValidationResult",
    "WebCandidateResource",
    "WebResourceDiscoveryService",
]
