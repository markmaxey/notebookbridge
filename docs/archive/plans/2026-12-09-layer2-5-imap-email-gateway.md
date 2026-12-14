# Layer 2.5: Universal IMAP Email Gateway Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `IMAPEmailAdapter` in [src/notebooklm/adapters/imap_adapter.py](../../../src/notebookbridge/adapters/imap_adapter.py) supporting Gmail, AOL, Outlook, and custom IMAP servers to authenticate, search inbox messages, parse MIME bodies/attachments, and extract verification magic links or OTP codes for gated registration handling.

**Architecture:** `IMAPEmailAdapter` wraps Python's standard `imaplib` and `email` modules in an async/sync-compatible adapter. It connects over IMAP SSL, authenticates with account credentials, searches inbox messages using IMAP search criteria, parses MIME payloads to extract clean text/HTML and attachments into `SourceDocument` instances, and uses regex extractors to isolate 6-digit verification codes and magic confirmation links.

**Tech Stack:** Python 3.11+, `imaplib`, `email`, `re`, `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md) (Layer 2.5)

## Global Constraints

- Manage dependencies strictly via `uv`. Standard library `imaplib` and `email` are used for core IMAP operations.
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Infrastructure adapters reside in `src/notebooklm/adapters/`.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Credential Authentication & Connection Handling:** `IMAPEmailAdapter` must support standard provider configurations (`GMAIL`, `AOL`, `OUTLOOK`, `CUSTOM`) and raise `IMAPAuthenticationError` on bad credentials.
- **Verification Code & Magic Link Extraction:** `extract_verification_code` and `extract_magic_link` must correctly extract 6-digit OTP codes and confirmation URLs from email bodies.
- **MIME Email Payload Parsing:** Email bodies (plain text & HTML cleaned via HTML cleaner) and attachments must be converted into clean `SourceDocument` entities with `ContextMetadata` (sender, subject, date).
- **Graceful Search Fallbacks & Error Isolation:** Empty search results or missing codes must raise `VerificationCodeNotFoundError` rather than silent None fallbacks (Pre-Mortem 2).

---

### Task 1: Implement `IMAPEmailAdapter`, MIME Email Parsing, and Verification Code Extraction

**Files:**
- Create: [src/notebooklm/adapters/imap_adapter.py](../../../src/notebookbridge/adapters/imap_adapter.py)
- Modify: [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py)
- Create: [tests/features/21_imap_adapter.feature](../../../tests/features/21_imap_adapter.feature)
- Create: [tests/step_defs/test_21_imap_adapter.py](../../../tests/step_defs/test_21_imap_adapter.py)

**Interfaces:**
- Produces: `IMAPProvider(Enum)` (`GMAIL`, `AOL`, `OUTLOOK`, `CUSTOM`), `IMAPAdapterError(Exception)`, `IMAPAuthenticationError(IMAPAdapterError)`, `IMAPConnectionError(IMAPAdapterError)`, `VerificationCodeNotFoundError(IMAPAdapterError)`
- Produces: `EmailMessageSummary(dataclass)` with `sender`, `subject`, `date`, `body_text`, `body_html`, `attachments`
- Produces: `IMAPEmailAdapter` with `connect()`, `disconnect()`, `search_inbox(subject_query: str = "", sender_query: str = "") -> list[EmailMessageSummary]`, `extract_verification_code(email: EmailMessageSummary) -> str`, `extract_magic_link(email: EmailMessageSummary) -> str`, `convert_to_source_documents(email: EmailMessageSummary) -> list[SourceDocument]`

- [ ] **Step 1: Write failing BDD test feature for IMAP Email Gateway Adapter**

Create [tests/features/21_imap_adapter.feature](../../../tests/features/21_imap_adapter.feature):
```gherkin
Feature: Universal IMAP Email Gateway Adapter
  Scenario: Parsing an email MIME message into EmailMessageSummary and SourceDocument
    Given a raw MIME email string containing sender "auth@notebooklm.google.com", subject "Your Verification Code", and 6-digit code "849201"
    When parsed by IMAPEmailAdapter helper methods
    Then the returned EmailMessageSummary should contain sender, subject, body, and extracted code "849201"

  Scenario: Extracting magic link URL from registration verification email
    Given an EmailMessageSummary containing a magic link "https://notebooklm.google.com/verify?token=abc123xyz"
    When extract_magic_link is called
    Then it should return "https://notebooklm.google.com/verify?token=abc123xyz"

  Scenario: Searching inbox with mock IMAP client returns matching messages
    Given an IMAPEmailAdapter connected with a mock IMAP server containing 2 verification emails
    When searching inbox for sender "auth@notebooklm.google.com"
    Then it should return 2 EmailMessageSummary results

  Scenario: Failing to find verification code in message body raises VerificationCodeNotFoundError
    Given an EmailMessageSummary with body text containing no 6-digit numbers or links
    When extract_verification_code is called
    Then it should raise VerificationCodeNotFoundError
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_21_imap_adapter.py](../../../tests/step_defs/test_21_imap_adapter.py)**

Create [tests/step_defs/test_21_imap_adapter.py](../../../tests/step_defs/test_21_imap_adapter.py) creating mock MIME messages, testing OTP regex matching, magic link extraction, and IMAP adapter connection/search behavior using mock `imaplib.IMAP4_SSL`.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_21_imap_adapter.py`
Expected: FAIL (module `notebooklm.adapters.imap_adapter` missing)

- [ ] **Step 4: Implement `IMAPEmailAdapter` in [src/notebooklm/adapters/imap_adapter.py](../../../src/notebookbridge/adapters/imap_adapter.py)**

```python
import email
import imaplib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from notebooklm.domain.models import ContextMetadata, SourceDocument


class IMAPProvider(Enum):
    GMAIL = ("imap.gmail.com", 993)
    AOL = ("imap.aol.com", 993)
    OUTLOOK = ("outlook.office365.com", 993)
    CUSTOM = ("", 993)


class IMAPAdapterError(Exception):
    """Base class for IMAP adapter exceptions."""


class IMAPAuthenticationError(IMAPAdapterError):
    """Raised when IMAP login credentials fail."""


class IMAPConnectionError(IMAPAdapterError):
    """Raised when IMAP server connection fails."""


class VerificationCodeNotFoundError(IMAPAdapterError):
    """Raised when OTP code or magic link cannot be found in email payload."""


@dataclass
class EmailMessageSummary:
    message_id: str
    sender: str
    subject: str
    date: str
    body_text: str
    body_html: str = ""
    attachments: list[tuple[str, bytes]] = field(default_factory=list)


class IMAPEmailAdapter:
    """Universal IMAP Email Adapter for gated auth email verification."""

    OTP_REGEX = re.compile(r"\b(\d{6})\b")
    MAGIC_LINK_REGEX = re.compile(
        r"https?://[^\s<>\"']+(?:verify|confirm|auth)[^\s<>\"']*", re.IGNORECASE
    )

    def __init__(
        self,
        username: str,
        password: str,
        provider: IMAPProvider = IMAPProvider.GMAIL,
        host: str | None = None,
        port: int = 993,
        client: Any | None = None,
    ) -> None:
        self.username = username
        self.password = password
        self.provider = provider
        self.host = host or provider.value[0]
        self.port = port or provider.value[1]
        self._client = client

    def connect(self) -> None:
        """Establish IMAP SSL connection and authenticate."""
        ...

    def disconnect(self) -> None:
        """Close mailbox and logout."""
        ...

    def search_inbox(
        self,
        subject_query: str = "",
        sender_query: str = "",
    ) -> list[EmailMessageSummary]:
        """Search INBOX for matching email messages."""
        ...

    def extract_verification_code(self, email_summary: EmailMessageSummary) -> str:
        """Extract 6-digit verification code from email body."""
        ...

    def extract_magic_link(self, email_summary: EmailMessageSummary) -> str:
        """Extract verification magic link URL from email body."""
        ...

    def convert_to_source_documents(
        self, email_summary: EmailMessageSummary
    ) -> list[SourceDocument]:
        """Convert email body and attachments into SourceDocument entities."""
        ...
```

- Update [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py) to export `IMAPEmailAdapter` and related exceptions.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/imap_adapter.py src/notebooklm/adapters/__init__.py tests/features/21_imap_adapter.feature tests/step_defs/test_21_imap_adapter.py
git commit -m "feat(adapters): implement IMAPEmailAdapter for gated auth email verification"
```
