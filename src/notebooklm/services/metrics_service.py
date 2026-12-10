"""System metrics collector service for real-time observability."""

from __future__ import annotations

import importlib
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, cast

try:
    import resource
except ImportError:
    resource = None  # type: ignore[assignment]


@dataclass
class SystemMetrics:
    """Dataclass storing system performance metrics snapshot."""

    cpu_percent: float
    ram_usage_mb: float
    vector_count: int
    search_latency_ms: float
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        """Serialize metrics snapshot into dictionary representation."""
        return {
            "cpu_percent": self.cpu_percent,
            "ram_usage_mb": self.ram_usage_mb,
            "vector_count": self.vector_count,
            "search_latency_ms": self.search_latency_ms,
            "timestamp": self.timestamp,
        }


class SystemMetricsCollector:
    """Collector service for tracking CPU, RAM, vector count, and search latency."""

    def __init__(self, vector_engine: object | None = None) -> None:
        """Initialize collector with optional vector search engine."""
        self._lock = threading.Lock()
        self.vector_engine: object | None = vector_engine
        self._search_latency_ms: float = 0.0
        self._manual_vector_count: int | None = None
        self._manual_cpu_percent: float | None = None
        self._manual_ram_usage_mb: float | None = None

    def record_search_latency(self, latency_ms: float) -> None:
        """Record latest vector search latency measurement in milliseconds."""
        with self._lock:
            self._search_latency_ms = float(latency_ms)

    def set_vector_count(self, count: int) -> None:
        """Set manual override for vector count."""
        with self._lock:
            self._manual_vector_count = count

    def set_cpu_percent(self, percent: float) -> None:
        """Set manual override for CPU percentage."""
        with self._lock:
            self._manual_cpu_percent = percent

    def set_ram_usage_mb(self, ram_mb: float) -> None:
        """Set manual override for RAM usage in MB."""
        with self._lock:
            self._manual_ram_usage_mb = ram_mb

    def collect_metrics(self) -> SystemMetrics:
        """Collect current snapshot of system metrics."""
        with self._lock:
            if self._manual_cpu_percent is not None:
                cpu = self._manual_cpu_percent
            else:
                cpu = self._get_cpu_percent()

            if self._manual_ram_usage_mb is not None:
                ram = self._manual_ram_usage_mb
            else:
                ram = self._get_ram_usage_mb()

            if self._manual_vector_count is not None:
                v_count = self._manual_vector_count
            elif self.vector_engine is not None and hasattr(self.vector_engine, "get_index_stats"):
                engine = cast("Any", self.vector_engine)
                stats = engine.get_index_stats()
                v_count = int(
                    stats.get(
                        "total_embeddings",
                        stats.get("total_vectors", stats.get("vector_count", 0)),
                    )
                )
            elif self.vector_engine is not None and hasattr(self.vector_engine, "count"):
                engine = cast("Any", self.vector_engine)
                v_count = int(engine.count())
            else:
                v_count = 0

            latency = self._search_latency_ms

            return SystemMetrics(
                cpu_percent=cpu,
                ram_usage_mb=ram,
                vector_count=v_count,
                search_latency_ms=latency,
            )

    def _get_cpu_percent(self) -> float:
        """Determine current CPU percentage using psutil or system load average fallback."""
        try:
            psutil = importlib.import_module("psutil")
        except Exception:  # noqa: BLE001
            try:
                load = os.getloadavg()[0]
                count = os.cpu_count() or 1
                return min(100.0, max(0.0, round((load / count) * 100, 2)))
            except Exception:  # noqa: BLE001
                return 0.0
        else:
            return float(psutil.cpu_percent(interval=None))

    def _get_ram_usage_mb(self) -> float:
        """Determine process RAM usage in megabytes using psutil or resource fallback."""
        try:
            psutil = importlib.import_module("psutil")
        except Exception:  # noqa: BLE001
            if resource is None:
                return 0.0
            try:
                rusage = resource.getrusage(resource.RUSAGE_SELF)
            except Exception:  # noqa: BLE001
                return 0.0
            else:
                return round(rusage.ru_maxrss / 1024, 2)
        else:
            process = psutil.Process()
            return round(process.memory_info().rss / (1024 * 1024), 2)
