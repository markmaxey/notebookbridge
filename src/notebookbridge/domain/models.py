"""Pure domain models, value objects, and domain aggregate roots."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime

from notebookbridge.domain.exceptions import ValidationError

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HASH_HEX_REGEX = re.compile(r"^[0-9a-f]{64}$")


MIN_BLANK_LINES_COLLAPSE = 3
FENCE_START_REGEX = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")


def _flush_blank_lines(result: list[str], count: int) -> None:
    if count > 0:
        result.extend([""] * (1 if count >= MIN_BLANK_LINES_COLLAPSE else count))


def _parse_fence_start(line: str) -> tuple[str, int] | None:
    """Return (fence_char, fence_length) if line opens a code fence, else None."""
    match = FENCE_START_REGEX.match(line)
    if not match:
        return None
    cand_fence, info = match.group(1), match.group(2)
    char = cand_fence[0]
    if (char == "`" and "`" in info) or (char == "~" and "~" in info):
        return None
    return char, len(cand_fence)


@dataclass(frozen=True)
class ContentHash:
    """Immutable SHA-256 content hash value object."""

    hash_value: str

    def __post_init__(self) -> None:
        if not HASH_HEX_REGEX.match(self.hash_value):
            msg = (
                f"Invalid SHA-256 hash value: {self.hash_value!r}. "
                "Must be a 64-character lowercase hex string."
            )
            raise ValidationError(msg)

    @classmethod
    def from_payload(cls, payload: str | bytes) -> "ContentHash":
        """Compute a SHA-256 ContentHash from a string or bytes payload."""
        data = payload.encode("utf-8") if isinstance(payload, str) else payload
        return cls(hash_value=hashlib.sha256(data).hexdigest())

    @classmethod
    def from_string(cls, hash_str: str) -> "ContentHash":
        """Construct a ContentHash from an existing hex string."""
        return cls(hash_value=hash_str.strip().lower())

    @classmethod
    def from_logical_payload(cls, text: str) -> "ContentHash":
        """Compute a SHA-256 ContentHash from a logically normalized text payload.

        Normalizes Unicode to NFC, normalizes line endings to LF, strips trailing line
        whitespace, collapses runs of spaces/tabs and excessive blank lines outside
        Markdown code fences, while preserving case and code fence leading indentation.
        """
        norm_text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")

        result: list[str] = []
        in_fence = False
        fence_char = ""
        fence_len = 0
        blank_count = 0

        for line in norm_text.split("\n"):
            if in_fence:
                pattern = rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
                if re.match(pattern, line):
                    in_fence = False
                result.append(line.rstrip(" \t"))
                continue

            fence_info = _parse_fence_start(line)
            if fence_info is not None:
                fence_char, fence_len = fence_info
                in_fence = True
                _flush_blank_lines(result, blank_count)
                blank_count = 0
                result.append(line.rstrip(" \t"))
                continue

            stripped = line.rstrip(" \t")
            if not stripped:
                blank_count += 1
            else:
                _flush_blank_lines(result, blank_count)
                blank_count = 0
                result.append(re.sub(r"[ \t]+", " ", stripped))

        _flush_blank_lines(result, blank_count)
        return cls.from_payload("\n".join(result))

    def __str__(self) -> str:
        """Return the hex hash string representation."""
        return self.hash_value


@dataclass(frozen=True)
class ContextMetadata:
    """Immutable context metadata associated with a source document."""

    source_url: str = ""
    title: str = ""
    author: str = ""
    created_at: str = ""
    breadcrumbs: tuple[str, ...] = field(default_factory=tuple)
    filename: str = ""
    content_type: str = ""
    file_size: int = 0
    sender: str = ""
    subject: str = ""
    date: str = ""
    is_attachment: bool = False
    is_cached: bool = False
    is_local: bool = False
    scraped_at: str = ""
    creation_date: str = ""
    modification_date: str = ""
    resource_location: str = ""
    duration_seconds: int = 0
    file_format: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            object.__setattr__(self, "created_at", datetime.now(UTC).isoformat())
        if not self.scraped_at:
            object.__setattr__(self, "scraped_at", datetime.now(UTC).isoformat())
        if not self.resource_location:
            loc = self.source_url or self.filename
            object.__setattr__(self, "resource_location", loc)


@dataclass(frozen=True)
class GatedRegistrationProfile:
    """Immutable user profile representation for gated content registration."""

    name: str
    primary_email: str
    secondary_email: str | None = None
    username: str | None = None
    password: str | None = None

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            msg = "Profile name cannot be empty."
            raise ValidationError(msg)
        if not EMAIL_REGEX.match(self.primary_email):
            msg = f"Invalid primary email format: {self.primary_email!r}"
            raise ValidationError(msg)
        if self.secondary_email and not EMAIL_REGEX.match(self.secondary_email):
            msg = f"Invalid secondary email format: {self.secondary_email!r}"
            raise ValidationError(msg)


@dataclass(frozen=True)
class SourceDocument:
    """Domain entity representing a single extracted document."""

    id: str = ""
    title: str = ""
    content: str = ""
    metadata: ContextMetadata = field(default_factory=ContextMetadata)
    content_hash: ContentHash | None = None
    source_id: str = ""
    url: str = ""

    def __post_init__(self) -> None:
        doc_id = self.id or self.source_id
        object.__setattr__(self, "id", doc_id)
        object.__setattr__(self, "source_id", doc_id)

        target_url = self.url or (self.metadata.source_url if self.metadata else "")
        object.__setattr__(self, "url", target_url)

        if target_url and (not self.metadata or not self.metadata.source_url):
            new_meta = ContextMetadata(
                source_url=target_url,
                title=(
                    self.metadata.title if self.metadata and self.metadata.title else self.title
                ),
                author=self.metadata.author if self.metadata else "",
                created_at=self.metadata.created_at if self.metadata else "",
                breadcrumbs=self.metadata.breadcrumbs if self.metadata else (),
            )
            object.__setattr__(self, "metadata", new_meta)

        if self.content_hash is None:
            computed = ContentHash.from_payload(self.content)
            object.__setattr__(self, "content_hash", computed)

    @property
    def word_count(self) -> int:
        """Returns the word count of the document content."""
        return len(self.content.split())

    @property
    def is_attachment(self) -> bool:
        """Returns True if the document is an email attachment."""
        return self.metadata.is_attachment if self.metadata else False

    @property
    def filename(self) -> str:
        """Returns the attachment filename if present."""
        return self.metadata.filename if self.metadata else ""

    @property
    def content_type(self) -> str:
        """Returns the MIME content type if present."""
        return self.metadata.content_type if self.metadata else ""

    @property
    def file_size(self) -> int:
        """Returns the attachment file size in bytes if present."""
        return self.metadata.file_size if self.metadata else 0

    @property
    def is_cached(self) -> bool:
        """Returns True if document is cached."""
        return self.metadata.is_cached if self.metadata else False

    @property
    def is_local(self) -> bool:
        """Returns True if document is stored locally."""
        return self.metadata.is_local if self.metadata else False


@dataclass(frozen=True)
class ConsolidatedSource:
    """Domain aggregate representing composite Markdown bounded by word limit."""

    id: str
    title: str
    content: str
    source_ids: tuple[str, ...] = field(default_factory=tuple)
    composite_hash: ContentHash | None = None

    def __post_init__(self) -> None:
        if self.composite_hash is None:
            computed = ContentHash.from_payload(self.content)
            object.__setattr__(self, "composite_hash", computed)

    @property
    def word_count(self) -> int:
        """Returns the total word count of the consolidated bundle."""
        return len(self.content.split())

    @property
    def consolidated_id(self) -> str:
        """Alias for id."""
        return self.id

    @property
    def combined_content(self) -> str:
        """Alias for content."""
        return self.content

    @property
    def total_word_count(self) -> int:
        """Alias for word_count."""
        return self.word_count

    @property
    def payload_hash(self) -> str:
        """Alias for composite_hash hash_value string."""
        return self.composite_hash.hash_value if self.composite_hash else ""


@dataclass(frozen=True)
class Notebook:
    """Aggregate root for target NotebookLM topic collections."""

    id: str
    name: str
    description: str = ""
    sources: tuple[ConsolidatedSource, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class TopicCluster:
    """Domain representation of a semantic topic cluster of SourceDocuments."""

    cluster_id: str
    title: str
    documents: tuple[SourceDocument, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if isinstance(self.documents, list):
            object.__setattr__(self, "documents", tuple(self.documents))

    @property
    def document_count(self) -> int:
        """Returns the number of documents in the cluster."""
        return len(self.documents)

    @property
    def source_ids(self) -> tuple[str, ...]:
        """Returns the tuple of source IDs included in this cluster."""
        return tuple(doc.id or doc.source_id for doc in self.documents)
