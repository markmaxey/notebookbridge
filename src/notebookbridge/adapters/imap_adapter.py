"""Universal IMAP Email Gateway Adapter for gated auth email verification."""

import contextlib
import email
import email.header
import imaplib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown

MIN_TUPLE_LEN = 2


class IMAPProvider(Enum):
    """Supported IMAP email service providers."""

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
    """Summary of an email message parsed from MIME payload."""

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

    def __init__(  # noqa: PLR0913
        self,
        username: str,
        password: str,
        provider: IMAPProvider = IMAPProvider.GMAIL,
        host: str | None = None,
        port: int = 993,
        client: Any | None = None,  # noqa: ANN401
        timeout: float = 30.0,
    ) -> None:
        self.username = username
        self.password = password
        self.provider = provider
        self.host = host or provider.value[0]
        self.port = port or provider.value[1]
        self.timeout = timeout
        self._client = client

    def connect(self) -> None:
        """Establish IMAP SSL connection and authenticate."""
        created_client = False
        if self._client is None:
            try:
                self._client = imaplib.IMAP4_SSL(self.host, self.port, timeout=self.timeout)
                created_client = True
            except (imaplib.IMAP4.error, OSError) as exc:
                msg = f"Failed to connect to IMAP server {self.host}:{self.port}"
                raise IMAPConnectionError(msg) from exc

        try:
            if hasattr(self._client, "login"):
                self._client.login(self.username, self.password)
        except imaplib.IMAP4.error as exc:
            if created_client:
                self.disconnect()
            msg = f"Authentication failed for user {self.username}"
            raise IMAPAuthenticationError(msg) from exc
        except OSError as exc:
            if created_client:
                self.disconnect()
            msg = f"IMAP connection error during login: {exc}"
            raise IMAPConnectionError(msg) from exc
        except Exception:
            if created_client:
                self.disconnect()
            raise

    def disconnect(self) -> None:
        """Close mailbox and logout."""
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.close()
            with contextlib.suppress(Exception):
                self._client.logout()
            self._client = None

    def search_inbox(
        self,
        subject_query: str = "",
        sender_query: str = "",
    ) -> list[EmailMessageSummary]:
        """Search INBOX for matching email messages."""
        if self._client is None:
            self.connect()

        if self._client is None:
            msg = "Could not establish connection to IMAP client"
            raise IMAPConnectionError(msg)

        status, _ = self._client.select("INBOX")
        if status != "OK":
            return []

        criteria = self._build_criteria(sender_query, subject_query)
        search_status, data = self._client.search(None, *criteria)
        if search_status != "OK" or not data or not data[0]:
            return []

        msg_ids = data[0].split()
        return self._fetch_messages(msg_ids)

    def _build_criteria(self, sender_query: str, subject_query: str) -> list[str]:
        criteria: list[str] = []
        if sender_query:
            criteria.extend(["FROM", f'"{self._sanitize_search_term(sender_query)}"'])
        if subject_query:
            criteria.extend(["SUBJECT", f'"{self._sanitize_search_term(subject_query)}"'])
        return criteria or ["ALL"]

    @staticmethod
    def _sanitize_search_term(term: str) -> str:
        if any(c in term for c in ("\r", "\n", "\x00")):
            msg = "IMAP search query cannot contain control characters or null bytes"
            raise ValueError(msg)
        return term.replace("\\", "\\\\").replace('"', '\\"')

    @staticmethod
    def _decode_payload(payload: bytes, charset: str | None) -> str:
        encoding = charset or "utf-8"
        try:
            return payload.decode(encoding, errors="replace")
        except LookupError:
            return payload.decode("utf-8", errors="replace")

    def _fetch_messages(self, msg_ids: list[bytes]) -> list[EmailMessageSummary]:
        results: list[EmailMessageSummary] = []
        if self._client is None:
            return results

        for msg_id in msg_ids:
            id_str = (
                msg_id.decode("utf-8", errors="replace")
                if isinstance(msg_id, bytes)
                else str(msg_id)
            )
            fetch_status, fetch_data = self._client.fetch(id_str, "(RFC822)")
            if fetch_status != "OK" or not fetch_data:
                continue

            raw_bytes: bytes | None = None
            for item in fetch_data:
                if (
                    isinstance(item, tuple)
                    and len(item) >= MIN_TUPLE_LEN
                    and isinstance(item[1], bytes)
                ):
                    raw_bytes = item[1]
                    break

            if raw_bytes:
                summary = self.parse_raw_mime(raw_bytes, message_id=id_str)
                results.append(summary)

        return results

    @staticmethod
    def _decode_header_value(raw_value: Any) -> str:  # noqa: ANN401
        if not raw_value:
            return ""
        text = str(raw_value)
        try:
            parts = email.header.decode_header(text)
        except Exception:  # noqa: BLE001
            return text
        decoded: list[str] = []
        for fragment, charset in parts:
            if isinstance(fragment, bytes):
                encoding = charset or "utf-8"
                try:
                    decoded.append(fragment.decode(encoding, errors="replace"))
                except LookupError:
                    decoded.append(fragment.decode("utf-8", errors="replace"))
            else:
                decoded.append(str(fragment))
        return "".join(decoded)

    def parse_raw_mime(self, raw_mime: str | bytes, message_id: str = "") -> EmailMessageSummary:
        """Parse a raw MIME string or bytes into an EmailMessageSummary."""
        if isinstance(raw_mime, str):
            msg = email.message_from_string(raw_mime)
        else:
            msg = email.message_from_bytes(raw_mime)

        sender = self._decode_header_value(msg.get("From", ""))
        subject = self._decode_header_value(msg.get("Subject", ""))
        date_hdr = self._decode_header_value(msg.get("Date", ""))
        msg_id = message_id or self._decode_header_value(msg.get("Message-ID", ""))

        body_text = ""
        body_html = ""
        attachments: list[tuple[str, bytes]] = []

        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", "")).lower()

            if part.is_multipart():
                continue

            filename = self._decode_header_value(part.get_filename()) or None
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue

            if "attachment" in disposition or filename:
                att_name = filename or "attachment"
                attachments.append((att_name, payload))
            elif content_type == "text/plain" and not body_text:
                body_text = self._decode_payload(payload, part.get_content_charset())
            elif content_type == "text/html" and not body_html:
                body_html = self._decode_payload(payload, part.get_content_charset())

        return EmailMessageSummary(
            message_id=msg_id,
            sender=sender,
            subject=subject,
            date=date_hdr,
            body_text=body_text,
            body_html=body_html,
            attachments=attachments,
        )

    def extract_verification_code(self, email_summary: EmailMessageSummary) -> str:
        """Extract 6-digit verification code from email body or subject."""
        for text in (
            email_summary.body_text,
            email_summary.body_html,
            email_summary.subject,
        ):
            if text:
                match = self.OTP_REGEX.search(text)
                if match:
                    return match.group(1)
        msg = "Verification code not found in email."
        raise VerificationCodeNotFoundError(msg)

    def extract_magic_link(self, email_summary: EmailMessageSummary) -> str:
        """Extract verification magic link URL from email body."""
        for text in (email_summary.body_text, email_summary.body_html):
            if text:
                match = self.MAGIC_LINK_REGEX.search(text)
                if match:
                    return match.group(0)
        msg = "Magic link not found in email."
        raise VerificationCodeNotFoundError(msg)

    def convert_to_source_documents(
        self, email_summary: EmailMessageSummary
    ) -> list[SourceDocument]:
        """Convert email body and attachments into SourceDocument entities."""
        docs: list[SourceDocument] = []

        content = email_summary.body_text
        if not content and email_summary.body_html:
            content = clean_html_to_markdown(email_summary.body_html)

        title = email_summary.subject or f"Email from {email_summary.sender}"
        doc_id = f"email_{email_summary.message_id}" if email_summary.message_id else "email_main"
        source_url = (
            f"email://{email_summary.message_id}" if email_summary.message_id else "email://inbox"
        )

        metadata = ContextMetadata(
            source_url=source_url,
            title=title,
            author=email_summary.sender,
            created_at=email_summary.date or "",
        )

        main_doc = SourceDocument(
            id=doc_id,
            title=title,
            content=content,
            metadata=metadata,
        )
        docs.append(main_doc)

        for idx, (att_name, att_bytes) in enumerate(email_summary.attachments, start=1):
            att_content = att_bytes.decode("utf-8", errors="replace")
            att_doc_id = f"{doc_id}_attachment_{idx}"
            att_source_url = (
                f"email://{email_summary.message_id}/{att_name}"
                if email_summary.message_id
                else f"email://inbox/{att_name}"
            )
            att_metadata = ContextMetadata(
                source_url=att_source_url,
                title=att_name,
                author=email_summary.sender,
                created_at=email_summary.date or "",
            )
            att_doc = SourceDocument(
                id=att_doc_id,
                title=att_name,
                content=att_content,
                metadata=att_metadata,
            )
            docs.append(att_doc)

        return docs
