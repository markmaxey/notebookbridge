"""Gmail Sent Mail & Attachment Scraper for extracting emails into SourceDocument objects."""

import contextlib
import email
import imaplib
import mimetypes
from email.header import decode_header
from email.message import Message
from typing import Any

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown

MIN_TUPLE_LEN = 2


class GmailScraperError(Exception):
    """Base exception for Gmail attachment scraper errors."""


class GmailAuthenticationError(GmailScraperError):
    """Raised when Gmail IMAP authentication fails."""


class GmailConnectionError(GmailScraperError):
    """Raised when Gmail IMAP connection fails."""


class GmailAttachmentScraper:
    """IMAP/Gmail scraper for selecting folders/labels and extracting email body and attachments."""

    DEFAULT_HOST = "imap.gmail.com"
    DEFAULT_PORT = 993

    def __init__(  # noqa: PLR0913
        self,
        username: str,
        password: str,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        client: Any | None = None,  # noqa: ANN401
        timeout: float = 30.0,
    ) -> None:
        self.username = username
        self.password = password
        self.host = host
        self.port = port
        self.timeout = timeout
        self._client = client

    def connect(self) -> None:
        """Establish IMAP SSL connection and authenticate with Gmail."""
        created_client = False
        if self._client is None:
            try:
                self._client = imaplib.IMAP4_SSL(self.host, self.port, timeout=self.timeout)
                created_client = True
            except (imaplib.IMAP4.error, OSError) as exc:
                msg = f"Failed to connect to IMAP server {self.host}:{self.port}"
                raise GmailConnectionError(msg) from exc

        try:
            if hasattr(self._client, "login"):
                self._client.login(self.username, self.password)
        except imaplib.IMAP4.error as exc:
            if created_client:
                self.disconnect()
            msg = f"Authentication failed for user {self.username}"
            raise GmailAuthenticationError(msg) from exc
        except OSError as exc:
            if created_client:
                self.disconnect()
            msg = f"Connection error during login: {exc}"
            raise GmailConnectionError(msg) from exc
        except Exception:
            if created_client:
                self.disconnect()
            raise

    def disconnect(self) -> None:
        """Close mailbox and logout from IMAP server."""
        if self._client is not None:
            with contextlib.suppress(Exception):
                self._client.close()
            with contextlib.suppress(Exception):
                self._client.logout()
            self._client = None

    def select_folder(self, folder_name: str = "[Gmail]/Sent Mail") -> bool:
        """Select an IMAP folder or label.

        Args:
            folder_name: Target folder or label (e.g. '[Gmail]/Sent Mail', 'INBOX').

        Returns:
            True if folder selection succeeded, False otherwise.
        """
        if any(c in folder_name for c in ("\r", "\n", "\x00")):
            msg = "IMAP folder name cannot contain control characters or null bytes"
            raise ValueError(msg)

        if self._client is None:
            self.connect()

        if self._client is None:
            msg = "IMAP client connection could not be established."
            raise GmailConnectionError(msg)

        escaped_folder = folder_name.replace("\\", "\\\\").replace('"', '\\"')
        formatted_folder = (
            folder_name
            if (folder_name.startswith('"') and folder_name.endswith('"'))
            else f'"{escaped_folder}"'
        )

        status, _ = self._client.select(formatted_folder)
        if status != "OK":
            status, _ = self._client.select(folder_name)
        return status == "OK"

    @staticmethod
    def _extract_raw_bytes(fetch_data: list[Any]) -> bytes | None:
        for item in fetch_data:
            if (
                isinstance(item, tuple)
                and len(item) >= MIN_TUPLE_LEN
                and isinstance(item[1], bytes)
            ):
                return item[1]
        return None

    def fetch_attachments(
        self,
        folder_name: str = "[Gmail]/Sent Mail",
        query: str = "ALL",
        limit: int | None = None,
        *,
        include_body: bool = True,
    ) -> list[SourceDocument]:
        """Fetch email messages from specified folder/label and parse into SourceDocuments.

        Args:
            folder_name: Folder or label to scrape.
            query: IMAP search criteria string.
            limit: Maximum number of messages to process.
            include_body: Whether to include the main email body text as a document.

        Returns:
            List of SourceDocument instances representing email body and attachments.
        """
        if any(c in query for c in ("\r", "\n", "\x00")):
            msg = "IMAP search query cannot contain control characters or null bytes"
            raise ValueError(msg)

        if limit is not None and limit <= 0:
            return []

        if not self.select_folder(folder_name):
            return []

        if self._client is None:
            return []

        status, data = self._client.search(None, query)
        if status != "OK" or not data or not data[0]:
            return []

        msg_ids = data[0].split()
        if limit is not None:
            msg_ids = msg_ids[:limit]

        documents: list[SourceDocument] = []
        for msg_id_bytes in msg_ids:
            msg_id = (
                msg_id_bytes.decode("utf-8", errors="replace")
                if isinstance(msg_id_bytes, bytes)
                else str(msg_id_bytes)
            )
            fetch_status, fetch_data = self._client.fetch(msg_id, "(RFC822)")
            if fetch_status != "OK" or not fetch_data:
                continue

            raw_bytes = self._extract_raw_bytes(fetch_data)
            if raw_bytes:
                docs = self.parse_raw_email(
                    raw_bytes,
                    message_id=msg_id,
                    folder_name=folder_name,
                    include_body=include_body,
                )
                documents.extend(docs)

        return documents

    def parse_raw_email(
        self,
        raw_mime: str | bytes,
        message_id: str = "",
        folder_name: str = "[Gmail]/Sent Mail",
        *,
        include_body: bool = True,
    ) -> list[SourceDocument]:
        """Parse raw MIME payload into SourceDocument instances for body and attachments."""
        msg = (
            email.message_from_string(raw_mime)
            if isinstance(raw_mime, str)
            else email.message_from_bytes(raw_mime)
        )

        sender = self._decode_header(msg.get("From", ""))
        subject = self._decode_header(msg.get("Subject", ""))
        date_str = str(msg.get("Date") or "")
        msg_id = message_id or str(msg.get("Message-ID") or "").strip() or "msg"

        body_text, body_html, attachment_parts = self._extract_parts(msg)
        docs: list[SourceDocument] = []

        if include_body:
            content = body_text or (clean_html_to_markdown(body_html) if body_html else "")
            body_meta = ContextMetadata(
                source_url=f"gmail://{folder_name}/{msg_id}",
                title=subject or f"Email from {sender}",
                author=sender,
                created_at=date_str,
                sender=sender,
                subject=subject,
                date=date_str,
                is_attachment=False,
            )
            docs.append(
                SourceDocument(
                    id=f"gmail_{msg_id}_body",
                    title=subject or f"Email from {sender}",
                    content=content or f"Subject: {subject}",
                    metadata=body_meta,
                )
            )

        for idx, (att_name, c_type, payload, att_charset) in enumerate(attachment_parts, start=1):
            file_size = len(payload)
            att_content = (
                self._decode_bytes(payload, att_charset)
                if c_type.startswith("text/")
                else f"Attachment binary content for {att_name} ({c_type}, {file_size} bytes)"
            )
            att_meta = ContextMetadata(
                source_url=f"gmail://{folder_name}/{msg_id}/{att_name}",
                title=att_name,
                author=sender,
                created_at=date_str,
                filename=att_name,
                content_type=c_type,
                file_size=file_size,
                sender=sender,
                subject=subject,
                date=date_str,
                is_attachment=True,
            )
            docs.append(
                SourceDocument(
                    id=f"gmail_{msg_id}_att_{idx}",
                    title=att_name,
                    content=att_content,
                    metadata=att_meta,
                )
            )

        return docs

    @staticmethod
    def _decode_header(value: Any) -> str:  # noqa: ANN401
        """Decode RFC 2047 encoded-word headers with safe fallback for unknown charsets."""
        if not value:
            return ""
        text = str(value)
        try:
            parts = decode_header(text)
        except Exception:  # noqa: BLE001
            return text
        chunks: list[str] = []
        for fragment, charset in parts:
            if isinstance(fragment, bytes):
                enc = charset or "utf-8"
                try:
                    chunks.append(fragment.decode(enc, errors="replace"))
                except LookupError:
                    chunks.append(fragment.decode("utf-8", errors="replace"))
            else:
                chunks.append(fragment)
        return "".join(chunks)

    @classmethod
    def _iter_outer_parts(cls, msg: Message) -> list[Message]:
        """Traverse MIME parts without descending into nested message/rfc822 bodies."""
        collected: list[Message] = []
        stack: list[Message] = [msg]
        while stack:
            current = stack.pop()
            if current.is_multipart():
                if current.get_content_type() == "message/rfc822":
                    collected.append(current)
                    continue
                payload = current.get_payload()
                if isinstance(payload, list):
                    stack.extend(child for child in reversed(payload) if isinstance(child, Message))
                continue
            collected.append(current)
        return collected

    @staticmethod
    def _decode_bytes(payload: bytes, charset: str | None) -> str:
        """Decode MIME byte payload using declared charset with UTF-8 fallback."""
        enc = charset or "utf-8"
        try:
            return payload.decode(enc, errors="replace")
        except LookupError:
            return payload.decode("utf-8", errors="replace")

    @classmethod
    def _extract_parts(
        cls, msg: Message
    ) -> tuple[str, str, list[tuple[str, str, bytes, str | None]]]:
        body_text = ""
        body_html = ""
        attachments: list[tuple[str, str, bytes, str | None]] = []

        for part in cls._iter_outer_parts(msg):
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", "")).lower()
            raw_filename = part.get_filename()
            filename = cls._decode_header(raw_filename) if raw_filename else None

            if part.is_multipart():
                if "attachment" in disposition or filename:
                    att_name = filename or "forwarded_message.eml"
                    attachments.append((att_name, content_type, part.as_bytes(), None))
                continue

            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue

            if "attachment" in disposition or filename:
                att_name = filename or "attachment"
                guessed_type, _ = mimetypes.guess_type(att_name)
                c_type = content_type or guessed_type or "application/octet-stream"
                attachments.append((att_name, c_type, payload, part.get_content_charset()))
            elif content_type == "text/plain" and not body_text:
                body_text = cls._decode_bytes(payload, part.get_content_charset())
            elif content_type == "text/html" and not body_html:
                body_html = cls._decode_bytes(payload, part.get_content_charset())

        return body_text, body_html, attachments
