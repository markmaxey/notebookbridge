"""PII-free diagnostic support bundle exporter."""

import json
import platform
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

from notebookbridge import __version__

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_\-\.\+]+@[a-zA-Z0-9_\-\.]+\.[a-zA-Z]+")
TOKEN_REGEX = re.compile(r"Bearer\s+[A-Za-z0-9_\-\.\+\/=]+", re.IGNORECASE)
PATH_REGEX = re.compile(
    r"((?:/home|/Users)/[a-zA-Z0-9_\-\.]+(?:/[^\s,;'\"]*)?|[A-Za-z]:\\[Uu]sers\\[a-zA-Z0-9_\-\.]+(?:\\[^\s,;'\"]*)?)"
)
IP_REGEX = re.compile(r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b")
SECRET_KEY_REGEX = re.compile(
    r'((?:(?:"?\b(?:password|passwd|passphrase|pass_phrase|secret|api_key|apikey|user_key|private_key|key|token|pin|pin_number|pincode|auth|credential|creds)"?))\s*[:=]\s*)(?:"[^"]*"|\'[^\']*\'|[^\s,;]+)',
    re.IGNORECASE,
)


def sanitize_pii(text: str) -> str:
    """Scrub sensitive PII (emails, tokens, passwords, user home paths, IPs) from text."""
    sanitized = EMAIL_REGEX.sub("[REDACTED_EMAIL]", text)
    sanitized = TOKEN_REGEX.sub("[REDACTED_TOKEN]", sanitized)
    sanitized = PATH_REGEX.sub("[REDACTED_PATH]", sanitized)
    sanitized = IP_REGEX.sub("[REDACTED_IP]", sanitized)
    return SECRET_KEY_REGEX.sub(r"\1[REDACTED_SECRET]", sanitized)


class DiagnosticExporter:
    """Exporter that packages system metadata and sanitized logs into a diagnostic zip bundle."""

    def collect_system_info(self) -> dict[str, Any]:
        """Collect non-PII system runtime information."""
        return {
            "python_version": sys.version,
            "platform": platform.platform(),
            "architecture": platform.architecture()[0],
            "system": platform.system(),
            "package": "notebooklm",
            "version": __version__,
        }

    def export_bundle(self, output_zip_path: Path, log_file_path: Path | None = None) -> Path:
        """Export system metadata and sanitized log entries to a target zip bundle file."""
        output_zip_path.parent.mkdir(parents=True, exist_ok=True)
        sys_info = self.collect_system_info()

        with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "system_info.json",
                json.dumps(sys_info, indent=2).encode("utf-8"),
            )

            if log_file_path and log_file_path.exists():
                raw_logs = log_file_path.read_text(encoding="utf-8", errors="replace")
                sanitized_logs = sanitize_pii(raw_logs)
                zf.writestr("errors.log", sanitized_logs.encode("utf-8"))
            else:
                zf.writestr("errors.log", "No error log file recorded.\n")

        return output_zip_path
