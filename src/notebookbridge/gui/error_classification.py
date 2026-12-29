"""Shared classifier for expected, recoverable user-facing GUI error conditions.

Used by ``universal_app.py`` and ``add_sync_wizard.py`` to suppress global GitHub
bug-report escalation for known user-actionable conditions while letting genuine
unexpected exceptions escalate normally.
"""

from __future__ import annotations

from notebookbridge.domain.exceptions import ValidationError

RECOVERABLE_ERROR_TYPE_NAMES: frozenset[str] = frozenset(
    {
        "OCREngineUnavailableError",
        "UnsupportedFormatError",
    }
)

RECOVERABLE_AUTH_MARKERS: tuple[str, ...] = (
    "not authenticated",
    "re-authenticate",
    "unauthenticated",
    "notebookbridge auth",
    "sign-in cancelled",
    "sign in cancelled",
    "sign-in canceled",
    "timed out before completing redirect",
    "incomplete auth",
    "redirect",
)

RECOVERABLE_SKIP_MARKERS: tuple[str, ...] = (
    "legacy .doc",
    "unsupported format",
    "cloud_placeholder",
    "cloud placeholder",
    "dehydrated",
    "tesseract",
    "ocr engine unavailable",
)


def is_recoverable_auth_error(exc: BaseException) -> bool:
    """Return True when ``exc`` indicates an expected auth/sign-in condition."""
    msg = str(exc).lower()
    if isinstance(exc, ValidationError) and any(
        marker in msg for marker in RECOVERABLE_AUTH_MARKERS
    ):
        return True
    return any(
        marker in msg
        for marker in (
            "not authenticated",
            "re-authenticate",
            "unauthenticated",
            "notebookbridge auth",
        )
    )


def is_recoverable_user_error(exc: BaseException) -> bool:
    """Return True when ``exc`` is an expected/recoverable condition, not a bug.

    Covers:
    - ``OCREngineUnavailableError`` (missing optional Tesseract binary)
    - Incomplete auth redirect / cancel / timeout ``ValidationError`` and unauthenticated notices
    - Legacy ``.doc`` skip warnings
    - Cloud-only placeholder / dehydrated file conditions
    """
    if type(exc).__name__ in RECOVERABLE_ERROR_TYPE_NAMES:
        return True
    if any(base.__name__ in RECOVERABLE_ERROR_TYPE_NAMES for base in type(exc).__mro__):
        return True
    if is_recoverable_auth_error(exc):
        return True
    msg = str(exc).lower()
    return any(marker in msg for marker in RECOVERABLE_SKIP_MARKERS)


def should_suppress_bug_report(exc: BaseException) -> bool:
    """Alias for ``is_recoverable_user_error`` communicating bug-report modal policy."""
    return is_recoverable_user_error(exc)


__all__ = [
    "RECOVERABLE_AUTH_MARKERS",
    "RECOVERABLE_ERROR_TYPE_NAMES",
    "RECOVERABLE_SKIP_MARKERS",
    "is_recoverable_auth_error",
    "is_recoverable_user_error",
    "should_suppress_bug_report",
]
