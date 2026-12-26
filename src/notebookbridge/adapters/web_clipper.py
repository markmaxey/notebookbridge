"""Web Clipper HTTP endpoint adapter for NotebookLM ingestion."""

import hashlib
import hmac
import json
import logging
import threading
from dataclasses import dataclass, field
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import TracebackType
from typing import Any, Self, cast
from urllib.parse import urlsplit

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown

logger = logging.getLogger(__name__)

MAX_CLIP_PAYLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB


@dataclass
class ClipperPayload:
    """Payload sent by web browser extension or bookmarklet for web page clipping."""

    url: str
    title: str = ""
    content: str = ""
    tags: list[str] = field(default_factory=list)
    auth_token: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ClipperPayload":
        """Construct a ClipperPayload from a dictionary."""
        tags = data.get("tags")
        if not isinstance(tags, list):
            tags = []
        metadata = data.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        return cls(
            url=str(data.get("url", "") or "").strip(),
            title=str(data.get("title", "") or "").strip(),
            content=str(data.get("content", "") or ""),
            tags=[str(t) for t in tags],
            auth_token=str(data.get("auth_token") or data.get("token") or "").strip(),
            metadata=metadata,
        )


class WebClipperServer(HTTPServer):
    """Custom HTTPServer holding a reference to WebClipperEndpoint."""

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler_class: type[BaseHTTPRequestHandler],
        endpoint: "WebClipperEndpoint",
    ) -> None:
        self.endpoint = endpoint
        super().__init__(server_address, request_handler_class)


class WebClipperHandler(BaseHTTPRequestHandler):
    """HTTP request handler processing /api/clip and /api/health."""

    @property
    def endpoint(self) -> "WebClipperEndpoint":
        """Return reference to parent WebClipperEndpoint."""
        return cast("WebClipperServer", self.server).endpoint

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Suppress default stderr log outputs."""
        logger.debug(format, *args)

    def do_GET(self) -> None:
        """Handle GET requests for health check."""
        if not _is_valid_host_header(self.headers.get("Host"), self.endpoint.host):
            self._send_json(
                403,
                {"status": "error", "message": "Forbidden: Invalid or untrusted Host header"},
            )
            return
        if self.path == "/api/health":
            self._send_json(200, {"status": "ok", "service": "web_clipper"})
        else:
            self._send_json(404, {"status": "error", "message": "Not Found"})

    def _drain_request_body(self) -> None:
        """Discard bounded unread POST body so Windows closes with FIN, not TCP RST."""
        raw_length = self.headers.get("Content-Length")
        if not raw_length:
            return
        try:
            remaining = int(raw_length)
        except ValueError:
            return
        if remaining <= 0 or remaining > MAX_CLIP_PAYLOAD_BYTES:
            return
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)

    def do_POST(self) -> None:
        """Handle POST requests for web clipping."""
        allowed, reason = _is_allowed_csrf_request(self.headers, self.endpoint.host)
        if not allowed:
            self._drain_request_body()
            self._send_json(403, {"status": "error", "message": reason})
            return
        if self.path == "/api/clip":
            self._handle_clip()
        else:
            self._drain_request_body()
            self._send_json(404, {"status": "error", "message": "Not Found"})

    def _handle_clip(self) -> None:
        raw_length = self.headers.get("Content-Length", "0")
        try:
            content_length = int(raw_length)
        except ValueError:
            self._send_json(400, {"status": "error", "message": "Invalid Content-Length header"})
            return

        if content_length < 0:
            self._send_json(400, {"status": "error", "message": "Invalid Content-Length header"})
            return

        if content_length > MAX_CLIP_PAYLOAD_BYTES:
            self._send_json(413, {"status": "error", "message": "Payload too large"})
            return

        body = self.rfile.read(content_length) if content_length > 0 else b""

        try:
            payload_dict = json.loads(body.decode("utf-8")) if body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"status": "error", "message": "Invalid JSON body"})
            return

        if not isinstance(payload_dict, dict):
            self._send_json(400, {"status": "error", "message": "JSON body must be an object"})
            return

        token_header = self.headers.get("Authorization")

        try:
            result = self.endpoint.handle_clip_request(payload_dict, token_header=token_header)
            self._send_json(200, result)
        except PermissionError as exc:
            self._send_json(401, {"status": "error", "message": str(exc)})
        except ValueError as exc:
            self._send_json(400, {"status": "error", "message": str(exc)})
        except Exception:
            logger.exception("WebClipper internal error while handling /api/clip")
            self._send_json(500, {"status": "error", "message": "Internal server error"})

    def _send_json(self, status_code: int, data: dict[str, Any]) -> None:
        response_bytes = json.dumps(data).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)


_ASCII_SPACE = 32
_ASCII_DEL = 127
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_EXTENSION_ORIGIN_SCHEMES = frozenset(
    {"chrome-extension", "moz-extension", "safari-web-extension", "extension"}
)
_WILDCARD_HOSTS = frozenset({"", "0.0.0.0", "::"})  # noqa: S104  # nosec B104
_FORBIDDEN_HOST_CHARS = frozenset({"/", "\\", "@", "?", "#", " ", "\t"})


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in value)


def _allowed_hosts(bound_host: str) -> frozenset[str]:
    normalized = bound_host.strip().lower().strip("[]")
    if normalized and normalized not in _WILDCARD_HOSTS:
        return _LOOPBACK_HOSTS | {normalized}
    return _LOOPBACK_HOSTS


def _is_valid_host_header(host_header: str | None, bound_host: str) -> bool:
    """Validate Host header to prevent DNS rebinding against the local endpoint."""
    if host_header is None:
        return True
    if not host_header or _has_control_chars(host_header):
        return False
    if any(ch in host_header for ch in _FORBIDDEN_HOST_CHARS):
        return False
    try:
        parsed = urlsplit(f"http://{host_header}")
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return False
    if (
        not hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
    ):
        return False
    return hostname.lower() in _allowed_hosts(bound_host)


def _is_trusted_extension_origin(origin_header: str | None) -> bool:
    if not origin_header or _has_control_chars(origin_header):
        return False
    try:
        parsed = urlsplit(origin_header)
    except ValueError:
        return False
    return parsed.scheme.lower() in _EXTENSION_ORIGIN_SCHEMES and bool(parsed.netloc)


def _is_allowed_origin_header(origin_header: str | None, bound_host: str) -> bool:
    """Allow omitted Origin (CLI/extensions) and loopback or extension origins only."""
    if origin_header is None:
        return True
    stripped = origin_header.strip()
    if _has_control_chars(origin_header) or not stripped or stripped.lower() == "null":
        return False
    try:
        parsed = urlsplit(stripped)
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return False
    scheme = parsed.scheme.lower()
    if scheme in _EXTENSION_ORIGIN_SCHEMES:
        return bool(parsed.netloc)
    return (
        scheme in ("http", "https")
        and bool(hostname)
        and parsed.username is None
        and parsed.password is None
        and parsed.path in ("", "/")
        and not parsed.query
        and not parsed.fragment
        and (hostname or "").lower() in _allowed_hosts(bound_host)
    )


def _is_allowed_csrf_request(headers: Message, bound_host: str) -> tuple[bool, str]:
    """Check Host, Origin, and Sec-Fetch-Site headers for cross-origin CSRF/rebinding."""
    if not _is_valid_host_header(headers.get("Host"), bound_host):
        return False, "Forbidden: Invalid or untrusted Host header"
    origin_header = headers.get("Origin")
    if not _is_allowed_origin_header(origin_header, bound_host):
        return False, "Forbidden: Untrusted Origin header"
    sec_fetch_site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site == "cross-site" and not _is_trusted_extension_origin(origin_header):
        return False, "Forbidden: Cross-site request blocked"
    return True, ""


def _validate_clip_url(url: str) -> None:
    if not url:
        msg = "Invalid payload: 'url' field is required"
        raise ValueError(msg)
    if _has_control_chars(url):
        msg = "Invalid payload: 'url' contains control characters"
        raise ValueError(msg)
    try:
        parsed_url = urlsplit(url)
        host = parsed_url.hostname
    except ValueError as exc:
        msg = f"Invalid payload: malformed URL: {url!r}"
        raise ValueError(msg) from exc
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc or not host:
        msg = f"Invalid payload: disallowed URL scheme or host: {parsed_url.scheme!r}"
        raise ValueError(msg)


def _resolve_source_id(raw_source_id: Any, url: str) -> str:  # noqa: ANN401
    if not raw_source_id:
        url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
        return f"clip_{url_hash}"
    source_id = str(raw_source_id)
    if (
        "/" in source_id
        or "\\" in source_id
        or ".." in source_id
        or any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in source_id)
    ):
        msg = f"Invalid payload: unsafe 'source_id': {source_id!r}"
        raise ValueError(msg)
    return source_id


class WebClipperEndpoint:
    """Server wrapper providing start(), stop(), is_running(), and request handling."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        auth_token: str | None = None,
        state: IngestionState | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.auth_token = auth_token
        self.state = state
        self._server: WebClipperServer | None = None
        self._thread: threading.Thread | None = None
        self._is_running = False

    def is_running(self) -> bool:
        """Return True if background HTTP server is running."""
        return self._is_running

    def start(self) -> None:
        """Start background HTTP server."""
        if self._is_running:
            return

        server = WebClipperServer((self.host, self.port), WebClipperHandler, endpoint=self)
        try:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
        except Exception:
            server.server_close()
            self._server = None
            self._thread = None
            self._is_running = False
            raise

        self._server = server
        self._thread = thread
        self.port = server.server_port
        self._is_running = True

    def stop(self) -> None:
        """Stop background HTTP server."""
        if not self._is_running or self._server is None:
            return

        server = self._server
        thread = self._thread
        try:
            server.shutdown()
        finally:
            server.server_close()
            if thread and thread.is_alive():
                thread.join(timeout=2.0)
            self._server = None
            self._thread = None
            self._is_running = False

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.stop()

    def handle_clip_request(
        self,
        payload_dict: dict[str, Any] | ClipperPayload,
        token_header: str | None = None,
    ) -> dict[str, Any]:
        """Validate token, clean HTML, and register state for clip request."""
        if isinstance(payload_dict, ClipperPayload):
            payload = payload_dict
            raw_dict = {
                "url": payload.url,
                "title": payload.title,
                "content": payload.content,
                "tags": payload.tags,
                "auth_token": payload.auth_token,
                "metadata": payload.metadata,
            }
        else:
            if not isinstance(payload_dict, dict):
                msg = "Invalid payload: JSON body must be an object"
                raise ValueError(msg)  # noqa: TRY004
            raw_dict = payload_dict
            payload = ClipperPayload.from_dict(raw_dict)

        # Validate Bearer auth token if required
        if self.auth_token:
            header_token: str | None = None
            if token_header:
                if token_header.lower().startswith("bearer "):
                    header_token = token_header[7:].strip()
                else:
                    header_token = token_header.strip()

            token = header_token or payload.auth_token
            if not token or not hmac.compare_digest(
                token.encode("utf-8"), self.auth_token.encode("utf-8")
            ):
                msg = "Unauthorized: Invalid or missing authentication token"
                raise PermissionError(msg)

        # Validate URL requirement
        _validate_clip_url(payload.url)

        # Perform HTML cleaning
        cleaned = clean_html_to_markdown(payload.content, url=payload.url)
        cleaned_content = cleaned if cleaned.strip() else payload.content.strip()

        source_id = _resolve_source_id(raw_dict.get("source_id"), payload.url)
        content_hash = ContentHash.from_payload(cleaned_content)

        # Register in state if state instance available
        if self.state is not None:
            self.state.register_source(
                source_id=source_id,
                content_hash=content_hash,
                notebooklm_id=f"pending_{source_id}",
            )

        return {
            "status": "success",
            "source_id": source_id,
            "url": payload.url,
            "title": payload.title,
            "cleaned_content": cleaned_content,
            "tags": payload.tags,
            "content_hash": str(content_hash),
            "metadata": payload.metadata,
        }
