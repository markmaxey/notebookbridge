"""PII-free diagnostic support bundle exporter."""

from __future__ import annotations

import contextlib
import getpass
import json
import os
import platform
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import platformdirs

from notebookbridge import __version__

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_\-\.\+]+@[a-zA-Z0-9_\-\.]+\.[a-zA-Z]+")
TOKEN_REGEX = re.compile(r"(?:Bearer|Basic)\s+[A-Za-z0-9_\-\.\+\/=%]+", re.IGNORECASE)
PATH_REGEX = re.compile(r"([A-Za-z]:[\\/][Uu]sers[\\/][^\s,;'\"]+|(?:/home|/Users)/[^\s,;'\"]+)")
IP_REGEX = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")
SECRET_KEY_REGEX = re.compile(
    r'((?:(?:"?\b(?:password|passwd|passphrase|pass_phrase|secret|gemini_api_key|api_key|apikey|user_key|private_key|key|access_token|token|pin|pin_number|pincode|auth|credential|creds)"?))\s*[:=]\s*)(?:"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^\s,;&}]+)',
    re.IGNORECASE,
)
GEMINI_KEY_REGEX = re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")
OPENAI_KEY_REGEX = re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b")
GITHUB_TOKEN_REGEX = re.compile(
    r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"
)
PROVIDER_TOKEN_REGEX = re.compile(
    r"\b(?:"
    r"glpat-[A-Za-z0-9_-]{20,}"
    r"|xox[bpoas]-[A-Za-z0-9-]{10,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|hf_[A-Za-z0-9]{20,}"
    r"|npm_[A-Za-z0-9]{20,}"
    r")\b"
)
CREDENTIALED_URL_REGEX = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s]+)@")
PEM_PRIVATE_KEY_REGEX = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)

_MIN_PII_TOKEN_LEN = 2
_LOG_TAIL_CHUNK_BYTES = 64 * 1024  # 64 KiB


def _read_log_tail(log_file_path: Path, max_bytes: int, max_lines: int) -> str:
    """Read at most the trailing max_bytes / max_lines from a log file without loading it whole."""
    with log_file_path.open("rb") as fh:
        fh.seek(0, os.SEEK_END)
        file_size = fh.tell()
        if file_size == 0 or max_bytes <= 0 or max_lines <= 0:
            return ""

        read_pos = file_size
        remaining_bytes = max_bytes
        chunks: list[bytes] = []
        newline_count = 0

        while read_pos > 0 and remaining_bytes > 0:
            chunk_size = min(_LOG_TAIL_CHUNK_BYTES, read_pos, remaining_bytes)
            read_pos -= chunk_size
            fh.seek(read_pos)
            chunk = fh.read(chunk_size)
            chunks.append(chunk)
            remaining_bytes -= len(chunk)
            newline_count += chunk.count(b"\n")
            if newline_count > max_lines:
                break

        raw_bytes = b"".join(reversed(chunks))

    truncated_from_start = read_pos > 0
    encoding = "utf-8" if truncated_from_start else "utf-8-sig"
    text = raw_bytes.decode(encoding, errors="replace")

    if truncated_from_start and "\n" in text:
        text = text.split("\n", 1)[1]

    lines = text.splitlines(keepends=True)
    if len(lines) > max_lines:
        lines = lines[-max_lines:]
    capped_text = "".join(lines)

    encoded = capped_text.encode("utf-8")
    if len(encoded) > max_bytes:
        encoded = encoded[-max_bytes:]
        capped_text = encoded.decode("utf-8", errors="ignore")
        if "\n" in capped_text:
            capped_text = capped_text.split("\n", 1)[1]

    return capped_text


def sanitize_pii(text: str) -> str:
    """Scrub sensitive PII (emails, tokens, passwords, user home paths, IPs, env dirs) from text."""
    sanitized = PEM_PRIVATE_KEY_REGEX.sub("[REDACTED_SECRET]", text)
    sanitized = CREDENTIALED_URL_REGEX.sub(r"\1[REDACTED_SECRET]@", sanitized)
    sanitized = EMAIL_REGEX.sub("[REDACTED_EMAIL]", sanitized)
    sanitized = TOKEN_REGEX.sub("[REDACTED_TOKEN]", sanitized)
    sanitized = IP_REGEX.sub("[REDACTED_IP]", sanitized)
    sanitized = SECRET_KEY_REGEX.sub(r"\1[REDACTED_SECRET]", sanitized)
    sanitized = GEMINI_KEY_REGEX.sub("[REDACTED_SECRET]", sanitized)
    sanitized = OPENAI_KEY_REGEX.sub("[REDACTED_SECRET]", sanitized)
    sanitized = GITHUB_TOKEN_REGEX.sub("[REDACTED_SECRET]", sanitized)
    sanitized = PROVIDER_TOKEN_REGEX.sub("[REDACTED_SECRET]", sanitized)

    # Tokenize user data and config directories
    with contextlib.suppress(Exception):
        data_dir = str(Path(platformdirs.user_data_dir("NotebookBridge")).resolve())
        sanitized = sanitized.replace(data_dir, "<DATA_DIR>")
        sanitized = sanitized.replace(data_dir.replace("\\", "/"), "<DATA_DIR>")

    with contextlib.suppress(Exception):
        config_dir = str(Path(platformdirs.user_config_dir("NotebookBridge")).resolve())
        sanitized = sanitized.replace(config_dir, "<CONFIG_DIR>")
        sanitized = sanitized.replace(config_dir.replace("\\", "/"), "<CONFIG_DIR>")

    # Tokenize environment directory paths (LOCALAPPDATA, APPDATA, USERPROFILE, HOME)
    for env_key in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME"):
        env_val = os.environ.get(env_key)
        if env_val and len(env_val.strip()) > _MIN_PII_TOKEN_LEN:
            val_clean = env_val.strip()
            val_fwd = val_clean.replace("\\", "/")
            val_bwd = val_clean.replace("/", "\\")
            for v in (val_clean, val_fwd, val_bwd):
                sanitized = sanitized.replace(v, f"<{env_key}>")

    # Scrub general Unix / Windows user home paths before standalone username substitution
    sanitized = PATH_REGEX.sub("[REDACTED_PATH]", sanitized)

    # Tokenize username
    with contextlib.suppress(Exception):
        user_name = getpass.getuser()
        if (
            user_name
            and len(user_name) > _MIN_PII_TOKEN_LEN
            and user_name.lower() not in ("root", "admin", "administrator")
        ):
            sanitized = re.sub(rf"\b{re.escape(user_name)}\b", "<USER>", sanitized)

    return sanitized


def _sanitize_error_value(value: Any) -> Any:  # noqa: ANN401
    """Recursively scrub PII from structured error context values."""
    if isinstance(value, str):
        return sanitize_pii(value)
    if isinstance(value, dict):
        return {sanitize_pii(str(k)): _sanitize_error_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_error_value(item) for item in value]
    if isinstance(value, int | float | bool) or value is None:
        return value
    return sanitize_pii(str(value))


def _format_error_context_log(error_context: dict[str, Any]) -> str:
    """Format sanitized error context into a human-readable errors.log section."""
    lines: list[str] = ["=== Error Context ==="]
    for label, key in (
        ("Exception Type", "exception_type"),
        ("Active View", "active_view"),
        ("Error Message", "error_message"),
    ):
        val = error_context.get(key)
        if val is not None and str(val).strip():
            lines.append(f"{label}: {str(val).strip()}")

    tb_val = error_context.get("traceback")
    if tb_val is not None and str(tb_val).strip():
        lines.extend(["", "--- Traceback ---", str(tb_val).strip()])

    recent_logs = error_context.get("recent_logs")
    if recent_logs is not None and str(recent_logs).strip():
        lines.extend(["", "--- Recent App Logs ---", str(recent_logs).strip()])

    return "\n".join(lines) + "\n"


class DiagnosticExporter:
    """Exporter that packages system metadata and sanitized logs into a diagnostic zip bundle."""

    MAX_LOG_BYTES: int = 2 * 1024 * 1024  # 2 MB
    MAX_LOG_LINES: int = 5000

    def collect_system_info(self) -> dict[str, Any]:
        """Collect non-PII system runtime information."""
        return {
            "python_version": sys.version,
            "platform": platform.platform(),
            "architecture": platform.architecture()[0],
            "system": platform.system(),
            "package": "notebookbridge",
            "version": __version__,
        }

    def export_bundle(
        self,
        output_zip_path: Path,
        log_file_path: Path | None = None,
        *,
        error_context: dict[str, Any] | None = None,
    ) -> Path:
        """Export system metadata, error context, and sanitized logs to a zip bundle file."""
        output_zip_path.parent.mkdir(parents=True, exist_ok=True)
        sys_info = self.collect_system_info()

        with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            sanitized_sys_info = sanitize_pii(json.dumps(sys_info, indent=2))
            zf.writestr(
                "system_info.json",
                sanitized_sys_info.encode("utf-8"),
            )

            log_sections: list[str] = []
            if error_context:
                sanitized_ctx = _sanitize_error_value(error_context)
                zf.writestr(
                    "error_context.json",
                    json.dumps(sanitized_ctx, indent=2).encode("utf-8"),
                )
                if isinstance(sanitized_ctx, dict):
                    log_sections.append(_format_error_context_log(sanitized_ctx))

            raw_logs: str | None = None
            if log_file_path:
                with contextlib.suppress(OSError, ValueError):
                    if log_file_path.is_file():
                        raw_logs = _read_log_tail(
                            log_file_path,
                            max_bytes=self.MAX_LOG_BYTES,
                            max_lines=self.MAX_LOG_LINES,
                        )

            if raw_logs is not None:
                log_sections.append(sanitize_pii(raw_logs))

            if log_sections:
                combined_body = "\n".join(
                    section.rstrip("\n") for section in log_sections if section
                )
                combined_logs = f"{combined_body}\n" if combined_body else ""
                zf.writestr("errors.log", combined_logs.encode("utf-8"))
            else:
                zf.writestr("errors.log", "No error log file recorded.\n")

        return output_zip_path
