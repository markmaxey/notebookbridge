"""Multi-target Webhook Relay Hub adapter for dispatching signed events."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, Self
from urllib.parse import urlsplit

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
    retry_on_status: list[int] = field(default_factory=lambda: [429, 500, 502, 503, 504])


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


_BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal"})
_ASCII_SPACE = 32
_ASCII_DEL = 127
_MAX_RETRY_DELAY_SECONDS = 60.0
_MAX_BACKOFF_EXPONENT = 30


def _parse_retry_after(
    header_value: str | None, max_delay: float = _MAX_RETRY_DELAY_SECONDS
) -> float | None:
    """Parse an HTTP Retry-After header (seconds or HTTP-date) clamped to [0, max_delay]."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        seconds = float(raw)
    except ValueError:
        try:
            retry_dt = parsedate_to_datetime(raw)
        except (TypeError, ValueError, IndexError):
            return None
        if retry_dt.tzinfo is None:
            retry_dt = retry_dt.replace(tzinfo=UTC)
        delta = (retry_dt - datetime.now(UTC)).total_seconds()
        return max(0.0, min(delta, max_delay))
    if math.isnan(seconds):
        return None
    return max(0.0, min(seconds, max_delay))


def _sleep_before_retry(
    attempts: int,
    max_retries: int,
    retry_after_delay: float | None,
    backoff_factor: float,
) -> None:
    """Sleep for Retry-After or capped exponential backoff if more retries remain."""
    if attempts >= max_retries:
        return
    delay = _compute_retry_delay(retry_after_delay, backoff_factor, attempts)
    if delay is not None:
        time.sleep(delay)


def _compute_retry_delay(
    retry_after_delay: float | None,
    backoff_factor: float,
    attempts: int,
) -> float | None:
    """Return the sleep duration before the next retry attempt, or None to skip sleeping."""
    if retry_after_delay is not None:
        return retry_after_delay
    if backoff_factor > 0:
        exp = min(attempts - 1, _MAX_BACKOFF_EXPONENT)
        return min(backoff_factor * (2**exp), _MAX_RETRY_DELAY_SECONDS)
    return None


def _validate_webhook_url(url: str, *, allow_local: bool = False) -> str | None:
    """Return an error message if a webhook URL is unsafe or an SSRF target, else None."""
    if (
        not isinstance(url, str)
        or not url
        or any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in url)
    ):
        return "Invalid webhook URL: empty or contains control characters"
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        return f"Invalid webhook URL: {exc}"
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return f"Disallowed webhook URL scheme or missing host: {parsed.scheme!r}"
    if allow_local:
        return None
    host = parsed.hostname.lower().rstrip(".")
    error: str | None = None
    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost"):
        error = f"Disallowed webhook target host: {host!r}"
    else:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is not None and isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if ip is not None and (
            ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
            or ip.is_private
            or ip.is_multicast
            or ip.is_reserved
        ):
            error = f"Disallowed webhook target IP: {host!r}"
    return error


def compute_signature(data_to_sign: dict[str, Any], secret: str) -> str:
    """Compute HMAC-SHA256 signature for dictionary data."""
    encoded_secret = secret.encode("utf-8")
    canonical_json = json.dumps(data_to_sign, sort_keys=True, allow_nan=False)
    return hmac.new(encoded_secret, canonical_json.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_signature(event_dict: dict[str, Any], secret: str) -> bool:
    """Verify HMAC-SHA256 signature for an event dictionary."""
    if not isinstance(event_dict, dict) or "signature" not in event_dict:
        return False
    raw_signature = event_dict["signature"]
    if not isinstance(raw_signature, str) or not raw_signature.isascii():
        return False
    data_to_sign = {
        "event_id": event_dict.get("event_id", ""),
        "event_type": event_dict.get("event_type", ""),
        "payload": event_dict.get("payload", {}),
        "timestamp": event_dict.get("timestamp", ""),
    }
    try:
        expected_signature = compute_signature(data_to_sign, secret)
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(raw_signature, expected_signature)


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
        *,
        allow_local: bool = False,
    ) -> None:
        self.default_secret = secret
        self.retry_policy = retry_policy or RetryPolicy()
        self._endpoints: dict[str, WebhookEndpoint] = {}
        self._http_client = http_client
        self._allow_local = allow_local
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

    def _prepare_signed_request(
        self,
        endpoint: WebhookEndpoint,
        event: WebhookEvent,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Return (signed_event_dict, headers) for endpoint dispatch."""
        signing_secret = endpoint.secret or self.default_secret
        data_to_sign = {
            "event_id": event.event_id,
            "event_type": event.event_type,
            "payload": event.payload,
            "timestamp": event.timestamp,
        }
        signature = compute_signature(data_to_sign, signing_secret)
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
        for header_name, header_value in headers.items():
            if not isinstance(header_name, str) or not isinstance(header_value, str):
                msg = f"Invalid header type for {header_name!r}: expected string"
                raise TypeError(msg)
            if any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in header_name) or any(
                ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in header_value
            ):
                msg = f"Invalid control character in header {header_name!r}"
                raise ValueError(msg)
        return event_data, headers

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

        url_error = _validate_webhook_url(endpoint.url, allow_local=self._allow_local)
        if url_error is not None:
            return WebhookDispatchResult(
                endpoint_url=endpoint.url,
                success=False,
                attempts=0,
                error=url_error,
            )

        try:
            event_data, headers = self._prepare_signed_request(endpoint, event)
        except (TypeError, ValueError) as exc:
            return WebhookDispatchResult(
                endpoint_url=endpoint.url,
                success=False,
                attempts=0,
                error=f"Payload serialization failed: {exc}",
            )

        attempts = 0
        last_error: str | None = None
        last_status: int | None = None
        last_body: str | None = None

        client = self._http_client or httpx.Client(timeout=self.retry_policy.timeout)
        close_client = self._http_client is None

        try:
            while attempts < self.retry_policy.max_retries:
                attempts += 1
                retry_after_delay: float | None = None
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
                    retry_after_delay = _parse_retry_after(
                        response.headers.get("Retry-After"),
                        max_delay=_MAX_RETRY_DELAY_SECONDS,
                    )
                except (httpx.TooManyRedirects, httpx.InvalidURL) as exc:
                    last_error = str(exc)
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)

                _sleep_before_retry(
                    attempts,
                    self.retry_policy.max_retries,
                    retry_after_delay,
                    self.retry_policy.backoff_factor,
                )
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
