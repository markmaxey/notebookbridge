"""Reusable deterministic offline fault-injection fixture builders."""

from __future__ import annotations

import json
import stat
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

from PIL import Image, ImageDraw

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
CORRUPT_PDF_BYTES = b"%PDF-1.4\n%%CORRUPT-TRUNCATED-OBJECT\n1 0 obj\n<< /Type /Catalog"
NON_UTF8_SAMPLE_BYTES = b"Caf\xe9 report \x93smart quotes\x94 invalid tail \xff\xfe\n"
DEFAULT_LOW_YIELD_TEXT = "Scan Header 01"


def build_corrupt_pdf(output_path: Path) -> Path:
    """Create a deterministic corrupted/truncated PDF file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(CORRUPT_PDF_BYTES)
    return output_path


def build_empty_docx(output_path: Path) -> Path:
    """Create a deterministic 0-byte DOCX file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(b"")
    return output_path


def build_ole2_doc(output_path: Path) -> Path:
    """Create a deterministic legacy OLE2 Compound File Binary ``.doc`` file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(OLE2_MAGIC + b"\x00" * 64)
    return output_path


def build_ole2_renamed_docx(output_path: Path) -> Path:
    """Create a legacy OLE2 binary file disguised with a ``.docx`` extension."""
    target = (
        output_path if output_path.suffix.lower() == ".docx" else output_path.with_suffix(".docx")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(OLE2_MAGIC + b"\x00" * 64)
    return target


def build_non_utf8_text(output_path: Path) -> Path:
    """Create a deterministic text file containing invalid UTF-8 byte sequences."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(NON_UTF8_SAMPLE_BYTES)
    return output_path


def build_low_yield_pdf(
    output_path: Path,
    header_text: str = DEFAULT_LOW_YIELD_TEXT,
) -> Path:
    """Create a deterministic image-heavy PDF yielding <80 non-whitespace chars/page."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (800, 300), color="white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 780, 280), outline="black", width=3)
    draw.text((40, 120), header_text, fill="black")
    img.save(output_path, "PDF", resolution=150.0)
    return output_path


def build_onedrive_placeholder(output_path: Path, label: str = "cloud_stub") -> Path:
    """Create a deterministic ``.onedrive_placeholder`` stub file."""
    target = (
        output_path
        if output_path.name.lower().endswith(".onedrive_placeholder")
        else output_path.with_name(f"{output_path.name}.onedrive_placeholder")
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "placeholder": True,
            "provider": "onedrive",
            "label": label,
            "hydrated": False,
        },
        indent=2,
        sort_keys=True,
    )
    target.write_text(payload + "\n", encoding="utf-8")
    return target


def build_expired_auth_state(output_path: Path) -> Path:
    """Create a deterministic expired auth state JSON stub."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "provider": "notebooklm",
        "authenticated": False,
        "expired": True,
        "expires_at": "2020-01-01T00:00:00Z",
        "cookies": [],
    }
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_path


def build_missing_runtime_stub(
    output_path: Path,
    runtime_name: str = "chromium",
) -> Path:
    """Create a deterministic descriptor simulating a missing Edge/Chromium runtime."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "runtime": runtime_name,
        "available": False,
        "executable_path": None,
        "reason": f"{runtime_name} executable not found in PATH or known install locations",
    }
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_path


@contextmanager
def readonly_directory(dir_path: Path) -> Iterator[Path]:
    """Create a read-only destination directory and restore write permissions on exit."""
    dir_path.mkdir(parents=True, exist_ok=True)
    original_mode = stat.S_IMODE(dir_path.stat().st_mode)
    readonly_mode = original_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
    dir_path.chmod(readonly_mode)
    try:
        yield dir_path
    finally:
        dir_path.chmod(original_mode)


class _FaultHTTPServerState:
    def __init__(self, status_codes: Sequence[int], retry_after: str = "1") -> None:
        self._codes = list(status_codes) or [500]
        self._index = 0
        self._lock = threading.Lock()
        self.retry_after = retry_after
        self.requests_seen: list[str] = []

    def next_status(self, path: str) -> int:
        with self._lock:
            self.requests_seen.append(path)
            code = self._codes[min(self._index, len(self._codes) - 1)]
            self._index += 1
            return code


@contextmanager
def local_http_fault_server(
    status_codes: Sequence[int] = (429, 500),
    retry_after: str = "1",
) -> Iterator[tuple[str, list[str]]]:
    """Yield ``(base_url, requests_seen)`` for an offline localhost HTTP fault server."""
    state = _FaultHTTPServerState(status_codes=status_codes, retry_after=retry_after)

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            code = state.next_status(self.path)
            body = json.dumps({"status": code, "path": self.path}).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if code == 429:
                self.send_header("Retry-After", state.retry_after)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", state.requests_seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def build_unicode_long_path(
    base_dir: Path,
    filename: str = "Résumé 日本語 Notes.txt",
    nested_levels: int = 4,
    segment_length: int = 40,
) -> Path:
    """Create a deep nested path with spaces, Unicode characters, and Windows-style length."""
    target_dir = base_dir
    for idx in range(nested_levels):
        prefix = f"Folder {idx} Café "
        pad_len = max(0, segment_length - len(prefix))
        segment = prefix + ("x" * pad_len)
        target_dir = target_dir / segment
    target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir / filename
