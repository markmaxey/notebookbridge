# Core Services (`services/`)

Business-logic services orchestrating consolidation, pruning, compaction, security scanning, parallel extraction, caching, audio STT/studio, and resilience.

```mermaid
flowchart TB
    Cons["consolidation.py & bundle_optimizer.py"] --> Dedup["deduplication_service.py"]
    Prune["pruning_service.py & redundancy_pruning.py"] --> Compact["notebook_compaction.py & streaming_compactor.py"]
    Sec["ci_security_gate.py, cve_audit_service.py & ast_security_service.py"]
    Audio["audio_studio_service.py & audio_downloader.py"]
    Res["resilience.py, checkpoint.py & session_recovery.py"]
```

## Table of Contents

- [Core Ingestion & Bundling Services](#core-ingestion--bundling-services)
- [Audio, Discovery & Target Services](#audio-discovery--target-services)
- [Resilience, Telemetry & Security Services](#resilience-telemetry--security-services)

## Core Ingestion & Bundling Services

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Services package marker |
| [bundle_optimizer.py](bundle_optimizer.py) | Capacity-aware notebook bundle sizing (`max_words`) |
| [consolidation.py](consolidation.py) | Multi-mode source bundling and composite SHA-256 hashing |
| [deduplication_service.py](deduplication_service.py) | Cross-run SHA-256 content deduplication |
| [notebook_compaction.py](notebook_compaction.py) | Single-notebook compaction and local `.nb`/Markdown export |
| [notebook_consolidation.py](notebook_consolidation.py) | Multi-notebook merge and compaction engine |
| [notebook_sync_coordinator.py](notebook_sync_coordinator.py) | Cross-notebook export fanout, compaction/merge orchestration, two-phase selective pruning, and safe local deletion |
| [parallel_extractor.py](parallel_extractor.py) | Worker-pool async extraction acceleration |
| [payload_cache.py](payload_cache.py) | Content-addressed payload cache and fast digest index |
| [pruning_service.py](pruning_service.py) | Relevance/boilerplate pruning with content-loss guardrail |
| [redundancy_pruning.py](redundancy_pruning.py) | Paragraph-level logical redundancy pruning |
| [semantic_clustering.py](semantic_clustering.py) | Topic clustering and auto-categorization pipeline |
| [source_library.py](source_library.py) | Uncompacted Source Library YAML frontmatter indexing, CAS blobs, and refcount vacuum |
| [streaming_compactor.py](streaming_compactor.py) | Streaming buffer zero-copy compaction |
| [sync_ledger.py](sync_ledger.py) | Bipartite sync ledger and one-way legacy state migration |

## Audio, Discovery & Target Services

| File | Description |
| :--- | :--- |
| [audio_downloader.py](audio_downloader.py) | Audio download and `$0.00` local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) STT fallback |
| [audio_studio_service.py](audio_studio_service.py) | Audio overview generation orchestrator |
| [citation_service.py](citation_service.py) | Source lineage and citation verification service |
| [resource_recommender.py](resource_recommender.py) | Description and context-based source recommender |
| [target_engine.py](target_engine.py) | Multi-target provider registry and auto-create engine |
| [web_discovery.py](web_discovery.py) | Web resource link discovery checklist engine |

## Resilience, Telemetry & Security Services

| File | Description |
| :--- | :--- |
| [ast_security_service.py](ast_security_service.py) | AST security flaw analyzer and auto-remediation |
| [benchmarks.py](benchmarks.py) | Throughput and latency benchmark runner |
| [checkpoint.py](checkpoint.py) | Batch execution checkpoint service |
| [ci_security_gate.py](ci_security_gate.py) | Unified CVE (`pip-audit`), AST, and `bandit` security gate |
| [cve_audit_service.py](cve_audit_service.py) | Dependency vulnerability audit and auto-upgrade service |
| [event_hub.py](event_hub.py) | Baseline async subscriber event hub |
| [hardened_event_hub.py](hardened_event_hub.py) | Thread-safe bounded-queue WebSocket event hub |
| [metrics_service.py](metrics_service.py) | System metrics collector |
| [policy.py](policy.py) | `robots.txt` and rate-throttling ethical crawl policy |
| [resilience.py](resilience.py) | Exponential backoff retry engine |
| [session_recovery.py](session_recovery.py) | Resumable checkpoint and run recovery engine |
| [subprocess_guard.py](subprocess_guard.py) | Timeout-enforced subprocess guard |
| [validation.py](validation.py) | Preflight health, disk threshold, PII, and session validator |
