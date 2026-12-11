import functools
import http.server
import socket
import socketserver
import threading
from collections.abc import Generator
from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir() -> Path:
    """Return absolute path to smoke test fixtures directory."""
    return Path(__file__).parent / "fixtures"


class QuietHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # Suppress HTTP server log output in test console


@pytest.fixture
def local_http_server(fixtures_dir: Path) -> Generator[str, None, None]:
    """Start threaded local HTTP server serving fixtures directory on free port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    handler_factory = functools.partial(QuietHTTPRequestHandler, directory=str(fixtures_dir))
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler_factory)

    server_thread = threading.Thread(target=httpd.serve_forever)
    server_thread.daemon = True
    server_thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        yield base_url
    finally:
        httpd.shutdown()
        httpd.server_close()
