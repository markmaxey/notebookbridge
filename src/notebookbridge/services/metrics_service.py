"""System metrics collector service for real-time observability."""

from __future__ import annotations

import importlib
import math
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any

try:
    resource: Any = importlib.import_module("resource")
except Exception:  # noqa: BLE001
    resource = None


@dataclass
class SystemMetrics:
    """Dataclass storing system performance metrics snapshot."""

    cpu_percent: float
    ram_usage_mb: float
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        """Serialize metrics snapshot into dictionary representation."""
        return {
            "cpu_percent": self.cpu_percent,
            "ram_usage_mb": self.ram_usage_mb,
            "timestamp": self.timestamp,
        }


class SystemMetricsCollector:
    """Collector service for tracking CPU and RAM usage."""

    def __init__(self) -> None:
        """Initialize metrics collector."""
        self._lock = threading.Lock()
        self._manual_cpu_percent: float | None = None
        self._manual_ram_usage_mb: float | None = None

    def set_cpu_percent(self, percent: float) -> None:
        """Set manual override for CPU percentage."""
        raw = float(percent)
        sanitized = min(100.0, max(0.0, raw)) if math.isfinite(raw) else 0.0
        with self._lock:
            self._manual_cpu_percent = sanitized

    def set_ram_usage_mb(self, ram_mb: float) -> None:
        """Set manual override for RAM usage in MB."""
        raw = float(ram_mb)
        sanitized = raw if math.isfinite(raw) and raw >= 0.0 else 0.0
        with self._lock:
            self._manual_ram_usage_mb = sanitized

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

            return SystemMetrics(
                cpu_percent=cpu,
                ram_usage_mb=ram,
            )

    def _get_cpu_percent(self) -> float:
        """Determine current CPU percentage using psutil or system load average fallback."""
        try:
            psutil = importlib.import_module("psutil")
            raw_cpu = float(psutil.cpu_percent(interval=None))
        except Exception:  # noqa: BLE001
            getloadavg_fn = getattr(os, "getloadavg", None)
            if getloadavg_fn is None:
                return 0.0
            try:
                load = float(getloadavg_fn()[0])
                if not math.isfinite(load) or load < 0.0:
                    return 0.0
                count = os.cpu_count() or 1
                return min(100.0, max(0.0, round((load / count) * 100, 2)))
            except Exception:  # noqa: BLE001
                return 0.0
        else:
            if not math.isfinite(raw_cpu):
                return 0.0
            return min(100.0, max(0.0, raw_cpu))

    def _get_ram_usage_mb(self) -> float:
        """Determine process RAM usage in megabytes using psutil or resource fallback."""
        try:
            psutil = importlib.import_module("psutil")
            process = psutil.Process()
            raw_ram = float(process.memory_info().rss) / (1024 * 1024)
        except Exception:  # noqa: BLE001
            if resource is None:
                return 0.0
            try:
                rusage = resource.getrusage(resource.RUSAGE_SELF)
                divisor = (1024 * 1024) if sys.platform == "darwin" else 1024
                raw_ram = float(rusage.ru_maxrss) / divisor
            except Exception:  # noqa: BLE001
                return 0.0
            else:
                if not math.isfinite(raw_ram) or raw_ram < 0.0:
                    return 0.0
                return round(raw_ram, 2)
        else:
            if not math.isfinite(raw_ram) or raw_ram < 0.0:
                return 0.0
            return round(raw_ram, 2)
