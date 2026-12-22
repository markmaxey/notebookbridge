"""Parallel worker pool and async document extraction engine."""

import asyncio
import concurrent.futures
import math
import multiprocessing
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.policy import EthicalCrawlingPolicy


def default_document_parser(payload: dict[str, Any]) -> SourceDocument:
    """Parse a document payload into a SourceDocument entity.

    Raises ValueError if payload is marked as malformed or corrupted.
    """
    if payload.get("is_malformed") or payload.get("corrupted") or payload.get("content") is None:
        doc_id = payload.get("id", "unknown")
        msg = f"Failed to parse document '{doc_id}': malformed or corrupted payload"
        raise ValueError(msg)

    doc_id = str(payload.get("id", f"doc_{time.monotonic()}"))
    title = str(payload.get("title", f"Document {doc_id}"))
    content = str(payload.get("content", ""))
    file_format = str(payload.get("format", payload.get("file_format", "text/plain")))
    url = str(payload.get("url", ""))
    raw_delay = payload.get("delay", 0.0)
    delay = float("nan") if isinstance(raw_delay, bool) else float(raw_delay)
    if not math.isfinite(delay):
        msg = f"Invalid delay for document '{doc_id}': {raw_delay!r}"
        raise ValueError(msg)

    if delay > 0:
        time.sleep(delay)

    metadata = ContextMetadata(
        source_url=url,
        title=title,
        file_format=file_format,
    )

    return SourceDocument(
        id=doc_id,
        title=title,
        content=content,
        url=url,
        metadata=metadata,
    )


@dataclass
class BatchExtractionResult:
    """Result of batch extraction process containing documents and quarantined errors."""

    successful_documents: list[SourceDocument] = field(default_factory=list)
    quarantined_errors: list[dict[str, Any]] = field(default_factory=list)
    total_processing_time: float = 0.0
    fetch_results: dict[str, str] = field(default_factory=dict)
    fetch_timestamps: dict[str, float] = field(default_factory=dict)

    @property
    def total_processed(self) -> int:
        """Total number of items processed in batch."""
        return len(self.successful_documents) + len(self.quarantined_errors)

    @property
    def success_count(self) -> int:
        """Count of successfully processed documents."""
        return len(self.successful_documents)

    @property
    def failure_count(self) -> int:
        """Count of failed or quarantined documents."""
        return len(self.quarantined_errors)


class ParallelExtractor:
    """Engine for parallel worker pool document parsing and async web fetch streaming."""

    def __init__(
        self,
        max_workers: int = 4,
        policy: EthicalCrawlingPolicy | None = None,
        *,
        use_process_pool: bool = True,
        mp_start_method: str | None = None,
    ) -> None:
        if isinstance(max_workers, bool) or max_workers <= 0:
            msg = f"max_workers must be greater than 0, got {max_workers}"
            raise ValidationError(msg)
        if mp_start_method is not None:
            valid_methods = multiprocessing.get_all_start_methods()
            if mp_start_method not in valid_methods:
                msg = (
                    f"Unsupported mp_start_method: {mp_start_method!r}. "
                    f"Expected one of {valid_methods}"
                )
                raise ValidationError(msg)
        self.max_workers = max_workers
        self.policy = policy or EthicalCrawlingPolicy()
        self.use_process_pool = use_process_pool
        self.mp_start_method = mp_start_method

    def process_batch(
        self,
        payloads: list[dict[str, Any]],
        parser_func: Callable[[dict[str, Any]], SourceDocument] | None = None,
    ) -> BatchExtractionResult:
        """Process a batch of document payloads in parallel using process or thread pool.

        Isolates exceptions per document to prevent batch failures.
        """
        if not payloads:
            return BatchExtractionResult(total_processing_time=0.0)

        parser = parser_func or default_document_parser
        start_time = time.monotonic()
        successful_docs: list[SourceDocument] = []
        quarantined: list[dict[str, Any]] = []

        executor: concurrent.futures.Executor
        if self.use_process_pool:
            if self.mp_start_method is not None:
                ctx = multiprocessing.get_context(self.mp_start_method)
                executor = concurrent.futures.ProcessPoolExecutor(
                    max_workers=self.max_workers, mp_context=ctx
                )
            else:
                executor = concurrent.futures.ProcessPoolExecutor(max_workers=self.max_workers)
        else:
            executor = concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers)

        with executor:
            future_to_payload = {executor.submit(parser, payload): payload for payload in payloads}
            for future in concurrent.futures.as_completed(future_to_payload):
                payload = future_to_payload[future]
                item_id = str(payload.get("id", "unknown"))
                try:
                    doc = future.result()
                    successful_docs.append(doc)
                except Exception as exc:  # noqa: BLE001
                    quarantined.append(
                        {
                            "item_id": item_id,
                            "error": str(exc),
                            "exception_type": type(exc).__name__,
                            "payload": payload,
                        }
                    )

        id_order = {str(p.get("id", "")): i for i, p in enumerate(payloads)}
        successful_docs.sort(key=lambda d: id_order.get(d.id, len(payloads)))

        total_time = time.monotonic() - start_time
        return BatchExtractionResult(
            successful_documents=successful_docs,
            quarantined_errors=quarantined,
            total_processing_time=total_time,
        )

    def _resolve_crawl_delay(
        self,
        delays: dict[str, float],
        target_url: str,
        target_domain: str,
    ) -> float:
        value = (
            delays[target_domain]
            if target_domain in delays
            else self.policy.get_crawl_delay(target_url)
        )
        if isinstance(value, bool) or not math.isfinite(value):
            msg = f"Invalid crawl_delay for domain '{target_domain}': {value!r}"
            raise ValueError(msg)
        return max(0.0, float(value))

    async def fetch_urls_async(
        self,
        urls: list[str],
        crawl_delays: dict[str, float] | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> BatchExtractionResult:
        """Fetch multiple URLs asynchronously using httpx while enforcing domain crawl delays."""
        if not urls:
            return BatchExtractionResult(total_processing_time=0.0)

        start_time = time.monotonic()
        delays = {k.lower(): v for k, v in (crawl_delays or {}).items()}
        domain_locks: dict[str, asyncio.Lock] = {}
        last_request_times: dict[str, float] = {}

        results: dict[str, str] = {}
        fetch_timestamps: dict[str, float] = {}
        quarantined: list[dict[str, Any]] = []
        successful_docs: list[SourceDocument] = []

        async def _fetch_single(url: str, client: httpx.AsyncClient) -> None:
            parsed = urlparse(url)
            domain = (parsed.netloc or "default").lower()

            lock = domain_locks.setdefault(domain, asyncio.Lock())

            async with lock:
                try:
                    crawl_delay = self._resolve_crawl_delay(delays, url, domain)
                except Exception as exc:  # noqa: BLE001
                    quarantined.append(
                        {
                            "item_id": url,
                            "error": str(exc),
                            "exception_type": type(exc).__name__,
                            "url": url,
                        }
                    )
                    return
                if domain in last_request_times:
                    elapsed = time.monotonic() - last_request_times[domain]
                    if elapsed < crawl_delay:
                        await asyncio.sleep(crawl_delay - elapsed)

                fetch_ts = time.monotonic()
                last_request_times[domain] = fetch_ts
                fetch_timestamps[url] = fetch_ts

            try:
                resp = await client.get(url)
                resp.raise_for_status()
                text = resp.text
                results[url] = text
                doc = SourceDocument(
                    id=url,
                    title=url,
                    content=text,
                    url=url,
                    metadata=ContextMetadata(source_url=url, file_format="text/html"),
                )
                successful_docs.append(doc)
            except Exception as exc:  # noqa: BLE001
                quarantined.append(
                    {
                        "item_id": url,
                        "error": str(exc),
                        "exception_type": type(exc).__name__,
                        "url": url,
                    }
                )

        should_close = False
        if http_client is None:
            http_client = httpx.AsyncClient(timeout=10.0, follow_redirects=True)
            should_close = True

        try:
            tasks = [_fetch_single(url, http_client) for url in urls]
            await asyncio.gather(*tasks)
        finally:
            if should_close:
                await http_client.aclose()

        total_time = time.monotonic() - start_time
        return BatchExtractionResult(
            successful_documents=successful_docs,
            quarantined_errors=quarantined,
            total_processing_time=total_time,
            fetch_results=results,
            fetch_timestamps=fetch_timestamps,
        )
