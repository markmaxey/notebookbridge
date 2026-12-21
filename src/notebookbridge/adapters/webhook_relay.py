"""Multi-target Webhook Relay Hub adapter for dispatching signed events."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from collections.abc import Callable

import httpx

logger = logging.getLogger(__name__)


class WebhookRelayError(Exception):
    """Base exception for Webhook Relay errors."""


class WebhookDispatchError(WebhookRelayError):
    """Raised when dispatching a webhook fails across endpoints."""


@dataclass
class RetryPolicy:
    """Retry policy configuration for webhook dispatch."""

    max_retries: int = 3
    backoff_factor: float = 0.1
    timeout: float = 5.0
    retry_on_status: list[int] = field(default_factory=lambda: [500, 502, 503, 504])


@dataclass
class WebhookEndpoint:
    """Target endpoint configuration."""

    url: str
    secret: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    enabled: bool = True


@dataclass
class WebhookEvent:
    """Structured JSON webhook event."""

    event_type: str
    payload: dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    signature: str = ""
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict[str, Any]:
        """Convert event to structured JSON dictionary."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "payload": self.payload,
            "timestamp": self.timestamp,
            "signature": self.signature,
        }


@dataclass
class WebhookDispatchResult:
    """Result summary for an endpoint dispatch operation."""

    endpoint_url: str
    success: bool
    status_code: int | None = None
    attempts: int = 1
    error: str | None = None
    response_body: str | None = None


def compute_signature(data_to_sign: dict[str, Any], secret: str) -> str:
    """Compute HMAC-SHA256 signature for dictionary data."""
    encoded_secret = secret.encode("utf-8")
    canonical_json = json.dumps(data_to_sign, sort_keys=True)
    return hmac.new(encoded_secret, canonical_json.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature(event_dict: dict[str, Any], secret: str) -> bool:
    """Verify HMAC-SHA256 signature for an event dictionary."""
    if not isinstance(event_dict, dict) or "signature" not in event_dict:
        return False
    received_signature = str(event_dict["signature"])
    data_to_sign = {
        "event_id": event_dict.get("event_id", ""),
        "event_type": event_dict.get("event_type", ""),
        "payload": event_dict.get("payload", {}),
        "timestamp": event_dict.get("timestamp", ""),
    }
    expected_signature = compute_signature(data_to_sign, secret)
    return hmac.compare_digest(received_signature, expected_signature)


def create_event(
    event_type: str,
    payload: dict[str, Any],
    secret: str,
    event_id: str | None = None,
    timestamp: str | None = None,
) -> WebhookEvent:
    """Create a new signed WebhookEvent."""
    t_stamp = timestamp or datetime.now(UTC).isoformat()
    e_id = event_id or uuid.uuid4().hex
    data_to_sign = {
        "event_id": e_id,
        "event_type": event_type,
        "payload": payload,
        "timestamp": t_stamp,
    }
    sig = compute_signature(data_to_sign, secret)
    return WebhookEvent(
        event_id=e_id,
        event_type=event_type,
        payload=payload,
        timestamp=t_stamp,
        signature=sig,
    )


class WebhookRelayHub:
    """Relay hub managing multi-target webhooks dispatch with retry policy and HMAC signing."""

    def __init__(
        self,
        endpoints: list[str | WebhookEndpoint] | None = None,
        secret: str = "default_secret",  # noqa: S107  # noqa: S107
        retry_policy: RetryPolicy | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.default_secret = secret
        self.retry_policy = retry_policy or RetryPolicy()
        self._endpoints: dict[str, WebhookEndpoint] = {}
        self._http_client = http_client
        self._executor = ThreadPoolExecutor(max_workers=4)

        if endpoints:
            for ep in endpoints:
                self.add_endpoint(ep)

    def add_endpoint(
        self, endpoint: str | WebhookEndpoint, secret: str | None = None
    ) -> WebhookEndpoint:
        """Add a target endpoint URL or configuration."""
        if isinstance(endpoint, str):
            ep = WebhookEndpoint(url=endpoint, secret=secret)
        else:
            ep = endpoint
            if secret and not ep.secret:
                ep.secret = secret
        self._endpoints[ep.url] = ep
        return ep

    def remove_endpoint(self, url: str) -> bool:
        """Remove a target endpoint by URL."""
        if url in self._endpoints:
            del self._endpoints[url]
            return True
        return False

    def get_endpoints(self) -> list[WebhookEndpoint]:
        """Return list of registered endpoints."""
        return list(self._endpoints.values())

    def create_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        timestamp: str | None = None,
        event_id: str | None = None,
        secret: str | None = None,
    ) -> WebhookEvent:
        """Create a structured WebhookEvent signed with HMAC-SHA256."""
        signing_secret = secret or self.default_secret
        return create_event(
            event_type=event_type,
            payload=payload,
            secret=signing_secret,
            event_id=event_id,
            timestamp=timestamp,
        )

    def dispatch_to_endpoint(
        self,
        endpoint: WebhookEndpoint,
        event: WebhookEvent,
    ) -> WebhookDispatchResult:
        """Dispatch a webhook event to a single endpoint with retry handling."""
        if not endpoint.enabled:
            return WebhookDispatchResult(
                endpoint_url=endpoint.url,
                success=False,
                error="Endpoint disabled",
            )

        signing_secret = endpoint.secret or self.default_secret
        data_to_sign = {
            "event_id": event.event_id,
            "event_type": event.event_type,
            "payload": event.payload,
            "timestamp": event.timestamp,
        }
        try:
            signature = compute_signature(data_to_sign, signing_secret)
        except (TypeError, ValueError) as exc:
            return WebhookDispatchResult(
                endpoint_url=endpoint.url,
                success=False,
                attempts=0,
                error=f"Payload serialization failed: {exc}",
            )

        event_data = event.to_dict()
        event_data["signature"] = signature

        headers = {
            "Content-Type": "application/json",
            "X-Event-Type": event.event_type,
            "X-Event-ID": event.event_id,
            "X-Hub-Signature-256": f"sha256={signature}",
            "X-NotebookBridge-Signature": f"sha256={signature}",
            **endpoint.headers,
        }

        attempts = 0
        last_error: str | None = None
        last_status: int | None = None
        last_body: str | None = None

        client = self._http_client or httpx.Client(timeout=self.retry_policy.timeout)
        close_client = self._http_client is None

        try:
            while attempts < self.retry_policy.max_retries:
                attempts += 1
                try:
                    response = client.post(
                        endpoint.url,
                        json=event_data,
                        headers=headers,
                    )
                    last_status = response.status_code
                    last_body = response.text
                    if response.is_success:
                        return WebhookDispatchResult(
                            endpoint_url=endpoint.url,
                            success=True,
                            status_code=last_status,
                            attempts=attempts,
                            response_body=last_body,
                        )

                    if last_status not in self.retry_policy.retry_on_status:
                        last_error = f"HTTP status {last_status}"
                        break
                    last_error = f"HTTP status {last_status}"
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)

                if (
                    attempts < self.retry_policy.max_retries
                    and self.retry_policy.backoff_factor > 0
                ):
                    time.sleep(self.retry_policy.backoff_factor * (2 ** (attempts - 1)))
        finally:
            if close_client:
                client.close()

        return WebhookDispatchResult(
            endpoint_url=endpoint.url,
            success=False,
            status_code=last_status,
            attempts=attempts,
            error=last_error or "Dispatch failed",
            response_body=last_body,
        )

    def dispatch_event(
        self,
        event: WebhookEvent | tuple[str, dict[str, Any]],
        target_urls: list[str] | None = None,
    ) -> list[WebhookDispatchResult]:
        """Dispatch structured event synchronously to endpoints."""
        if isinstance(event, tuple):
            event_obj = self.create_event(event_type=event[0], payload=event[1])
        else:
            event_obj = event

        targets: list[WebhookEndpoint] = []
        if target_urls is not None:
            for url in target_urls:
                if url in self._endpoints:
                    targets.append(self._endpoints[url])
                else:
                    targets.append(WebhookEndpoint(url=url))
        else:
            targets = list(self._endpoints.values())

        return [self.dispatch_to_endpoint(endpoint, event_obj) for endpoint in targets]

    def dispatch_event_nonblocking(
        self,
        event: WebhookEvent | tuple[str, dict[str, Any]],
        target_urls: list[str] | None = None,
        callback: Callable[[list[WebhookDispatchResult]], None] | None = None,
    ) -> Future[list[WebhookDispatchResult]]:
        """Dispatch event asynchronously using a thread pool executor (non-blocking)."""
        future = self._executor.submit(self.dispatch_event, event, target_urls)
        if callback:

            def _done_callback(fut: Future[list[WebhookDispatchResult]]) -> None:
                try:
                    res = fut.result()
                    callback(res)
                except Exception:
                    logger.exception("Nonblocking dispatch error")

            future.add_done_callback(_done_callback)
        return future

    async def dispatch_event_async(
        self,
        event: WebhookEvent | tuple[str, dict[str, Any]],
        target_urls: list[str] | None = None,
    ) -> list[WebhookDispatchResult]:
        """Async dispatch of event using loop executor."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._executor,
            self.dispatch_event,
            event,
            target_urls,
        )

    def close(self) -> None:
        """Shutdown executor resources."""
        self._executor.shutdown(wait=False)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
