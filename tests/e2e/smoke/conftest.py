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


@pytest.fixture
def local_http_server(fixtures_dir: Path) -> Generator[str, None, None]:
    """Start threaded local HTTP server serving fixtures directory on free port."""
    # Find free port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    class QuietHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(*args, directory=str(fixtures_dir), **kwargs)

        def log_message(self, format_str: str, *args: object) -> None:
            pass  # Suppress HTTP server log output in test console

    handler_class = QuietHTTPRequestHandler
    httpd = socketserver.TCPServer(("127.0.0.1", port), handler_class)

    server_thread = threading.Thread(target=httpd.serve_forever)
    server_thread.daemon = True
    server_thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        yield base_url
    finally:
        httpd.shutdown()
        httpd.server_close()
