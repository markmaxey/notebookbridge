"""System benchmarks service for end-to-end performance auditing and metric collection."""

from __future__ import annotations

import concurrent.futures
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from notebooklm.services.rag_service import RAGPipelineService


@dataclass
class BenchmarkResult:
    """Dataclass holding performance benchmark measurement results."""

    operations: int
    total_time_sec: float
    avg_latency_ms: float
    ops_per_sec: float
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert BenchmarkResult to a JSON-serializable dictionary."""
        return {
            "operations": self.operations,
            "total_time_sec": self.total_time_sec,
            "avg_latency_ms": self.avg_latency_ms,
            "ops_per_sec": self.ops_per_sec,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


class SystemBenchmarkRunner:
    """Runner for system-wide end-to-end performance benchmarks and audit metrics."""

    def __init__(self) -> None:
        """Initialize SystemBenchmarkRunner with empty results history."""
        self.results: list[BenchmarkResult] = []

    def benchmark_rag_query(
        self,
        rag_service: RAGPipelineService,
        query_str: str,
        iterations: int = 50,
    ) -> BenchmarkResult:
        """Benchmark RAG query synthesis and vector similarity search for given iterations."""
        start_t = time.perf_counter()
        last_response = None
        for _ in range(iterations):
            last_response = rag_service.query(query_str)
        end_t = time.perf_counter()

        total_time_sec = max(end_t - start_t, 1e-6)
        avg_latency_ms = (total_time_sec / iterations) * 1000.0
        ops_per_sec = iterations / total_time_sec

        result = BenchmarkResult(
            operations=iterations,
            total_time_sec=total_time_sec,
            avg_latency_ms=avg_latency_ms,
            ops_per_sec=ops_per_sec,
            metadata={
                "benchmark_type": "rag_query",
                "query": query_str,
                "last_response": last_response,
            },
        )
        self.results.append(result)
        return result

    def benchmark_rest_endpoints(
        self,
        client: Any,  # noqa: ANN401
        endpoint: str | list[str],
        payload: dict[str, Any] | list[dict[str, Any]] | None = None,
        iterations: int = 50,
    ) -> BenchmarkResult:
        """Benchmark FastAPI REST endpoints under concurrent or sequential calls."""
        endpoints = [endpoint] if isinstance(endpoint, str) else list(endpoint)
        payloads: list[dict[str, Any]] = []

        if payload is None:
            payloads = [{}] * len(endpoints)
        elif isinstance(payload, dict):
            payloads = [payload] * len(endpoints)
        else:
            payloads = list(payload)

        tasks: list[tuple[str, dict[str, Any]]] = []
        for i in range(iterations):
            ep = endpoints[i % len(endpoints)]
            pl = payloads[i % len(payloads)]
            tasks.append((ep, pl))

        def _make_request(task: tuple[str, dict[str, Any]]) -> Any:  # noqa: ANN401
            ep, pl = task
            return client.post(ep, json=pl)

        start_t = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            responses = list(executor.map(_make_request, tasks))
        end_t = time.perf_counter()

        total_operations = len(tasks)
        total_time_sec = max(end_t - start_t, 1e-6)
        avg_latency_ms = (total_time_sec / total_operations) * 1000.0
        ops_per_sec = total_operations / total_time_sec

        result = BenchmarkResult(
            operations=total_operations,
            total_time_sec=total_time_sec,
            avg_latency_ms=avg_latency_ms,
            ops_per_sec=ops_per_sec,
            metadata={
                "benchmark_type": "rest_endpoints",
                "endpoints": endpoints,
                "status_codes": [r.status_code for r in responses],
            },
        )
        self.results.append(result)
        return result

    def generate_audit_report(
        self,
        results: list[BenchmarkResult] | None = None,
    ) -> dict[str, Any]:
        """Generate an aggregate benchmark audit report dictionary."""
        target_results = self.results if results is None else results
        if not target_results:
            return {
                "total_operations": 0,
                "average_latency_ms": 0.0,
                "throughput_ops_sec": 0.0,
                "timestamp": datetime.now(UTC).isoformat(),
                "results": [],
            }

        total_ops = sum(r.operations for r in target_results)
        total_time = sum(r.total_time_sec for r in target_results)
        weighted_latency = (
            sum(r.avg_latency_ms * r.operations for r in target_results) / total_ops
            if total_ops > 0
            else 0.0
        )
        throughput = total_ops / total_time if total_time > 0 else 0.0

        return {
            "total_operations": total_ops,
            "average_latency_ms": weighted_latency,
            "throughput_ops_sec": throughput,
            "timestamp": datetime.now(UTC).isoformat(),
            "results": [r.to_dict() for r in target_results],
        }
