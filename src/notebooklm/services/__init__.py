"""Domain services module."""

from notebooklm.services.benchmarks import BenchmarkResult, SystemBenchmarkRunner
from notebooklm.services.bundle_optimizer import BundleOptimizer
from notebooklm.services.consolidation import ConsolidationMode, ConsolidationService
from notebooklm.services.deduplication_service import DeduplicationService
from notebooklm.services.event_hub import EventHub, PipelineEvent
from notebooklm.services.hardened_event_hub import HardenedEventHub
from notebooklm.services.metrics_service import SystemMetrics, SystemMetricsCollector
from notebooklm.services.policy import EthicalCrawlingPolicy
from notebooklm.services.pruning_service import SourcePruningEngine
from notebooklm.services.redundancy_pruning import RedundancyPruningService
from notebooklm.services.semantic_clustering import SemanticClusteringEngine
from notebooklm.services.session_recovery import SessionCheckpoint, SessionRecoveryEngine
from notebooklm.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
    SubprocessGuardError,
    SubprocessTimeoutError,
)
from notebooklm.services.target_engine import TargetProviderRegistry
from notebooklm.services.validation import PreflightValidator, ValidationResult
from notebooklm.services.web_discovery import WebCandidateResource, WebResourceDiscoveryService

__all__ = [
    "BenchmarkResult",
    "BundleOptimizer",
    "ConsolidationMode",
    "ConsolidationService",
    "DeduplicationService",
    "EthicalCrawlingPolicy",
    "EventHub",
    "HardenedEventHub",
    "PipelineEvent",
    "PreflightValidator",
    "RedundancyPruningService",
    "SemanticClusteringEngine",
    "SessionCheckpoint",
    "SessionRecoveryEngine",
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
