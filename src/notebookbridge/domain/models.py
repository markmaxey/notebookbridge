"""Pure domain models, value objects, and domain aggregate roots."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Self

from notebookbridge.domain.exceptions import ValidationError

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HASH_HEX_REGEX = re.compile(r"^[0-9a-f]{64}$")


class OriginProviderKind(StrEnum):
    """Source provenance origin provider classification."""

    LOCAL = "local"
    WEB = "web"
    GDRIVE = "gdrive"
    ONEDRIVE = "onedrive"
    DROPBOX = "dropbox"
    IMAP = "imap"
    MEDIA = "media"
    NOTEBOOKLM = "notebooklm"
    OBSIDIAN = "obsidian"
    ANYTHINGLLM = "anythingllm"
    LOCAL_RAG = "local_rag"


FENCE_START_REGEX = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")


def _flush_blank_lines(result: list[str], count: int) -> None:
    if count > 0:
        result.append("")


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
    origin_provider: str = ""
    origin_uri: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    origin_group: str = ""
    ocr_applied: bool = False
    transcription_tier: str = ""
    jit_fallback_notice: str = ""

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


SEMVER_PARTS_COUNT = 3

_PERIODIC_REPORT_RE = re.compile(
    r"(?i)(?:^|[\s_./-]|(?:\d{2,4})|(?:FY\d{2,4}))"
    r"(?:Q[1-4]|quarterly|annual|monthly|weekly|daily|biweekly|semiannual|"
    r"FY\d{2,4}|10-[KQ]|year[- ]end|W\d{1,2}|week[-_]?\d{1,2}|month[-_]?\d{1,2})"
    r"(?:$|[\s_./-])"
)


def is_periodic_report(name: str) -> bool:
    """Return True if name corresponds to a periodic report."""
    if not name or not name.strip():
        return False
    clean = name.split("?", 1)[0].split("#", 1)[0].strip()
    norm = clean.replace("\\", "/")
    file_name = PurePosixPath(norm).name or norm
    stem = PurePosixPath(file_name).stem if "." in file_name else file_name
    return bool(
        _PERIODIC_REPORT_RE.search(file_name)
        or _PERIODIC_REPORT_RE.search(stem)
        or _PERIODIC_REPORT_RE.search(clean)
    )


@dataclass(frozen=True)
class DocumentVersionInfo:
    """Version metadata extracted from a document title or filename."""

    doc_family: str
    version_key: tuple[int, tuple[int, ...]]
    raw_marker: str
    is_periodic: bool = False


_ISO_DATE_MARKER_RE = re.compile(r"(?:^|[\s_.-])(\d{4}-\d{2}-\d{2})$")
_COPY_MARKER_RE = re.compile(r"(?:^|[\s_.-])?\((\d+)\)$")
_VERSION_MARKER_RE = re.compile(r"(?:^|[\s_.-])v(\d+(?:\.\d+)*)$", re.IGNORECASE)
_REV_MARKER_RE = re.compile(r"(?:^|[\s_.-])(?:rev[-_.]?|r)(\d+(?:\.\d+)*)$", re.IGNORECASE)
_DRAFT_MARKER_RE = re.compile(r"(?:^|[\s_.-])draft[-_.]?(\d+(?:\.\d+)*)$", re.IGNORECASE)
_FILE_EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,7}$")


def _pad_semver_parts(raw_parts: str) -> tuple[int, ...]:
    parts = [int(x) for x in raw_parts.split(".")]
    while len(parts) < SEMVER_PARTS_COUNT:
        parts.append(0)
    return tuple(parts)


def _extract_version_marker(stem: str) -> tuple[str, tuple[int, tuple[int, ...]], str] | None:
    """Extract (doc_family, version_key, raw_marker) from stem if recognized."""
    m_date = _ISO_DATE_MARKER_RE.search(stem)
    if m_date:
        raw_marker = m_date.group(1)
        stem_without = stem[: m_date.start(1)].rstrip(" _.-")
        family = re.sub(r"[\s_.-]+", "_", stem_without.strip().lower())
        if family:
            return family, (1, tuple(int(x) for x in raw_marker.split("-"))), raw_marker

    m_copy = _COPY_MARKER_RE.search(stem)
    if m_copy:
        num = int(m_copy.group(1))
        stem_without = stem[: m_copy.start()].rstrip(" _.-")
        family = re.sub(r"[\s_.-]+", "_", stem_without.strip().lower())
        if family:
            return family, (2, (num, 0, 0)), f"({num})"

    for regex, prefix in (
        (_VERSION_MARKER_RE, "v"),
        (_REV_MARKER_RE, ""),
        (_DRAFT_MARKER_RE, ""),
    ):
        match = regex.search(stem)
        if match:
            raw = (prefix + match.group(1)) if prefix else stem[match.start() :].strip(" _.-")
            stem_without = stem[: match.start()].rstrip(" _.-")
            family = re.sub(r"[\s_.-]+", "_", stem_without.strip().lower())
            if family:
                return family, (2, _pad_semver_parts(match.group(1))), raw

    return None


def parse_document_version(title_or_id: str) -> DocumentVersionInfo | None:
    """Extract document version family and comparable key if not a periodic report."""
    if not title_or_id or not title_or_id.strip() or is_periodic_report(title_or_id):
        return None

    clean = title_or_id.split("?", 1)[0].split("#", 1)[0].strip()
    norm = clean.replace("\\", "/")
    file_name = PurePosixPath(norm).name or norm
    if _FILE_EXT_RE.search(file_name) and not _VERSION_MARKER_RE.search(file_name):
        stem = _FILE_EXT_RE.sub("", file_name)
    else:
        stem = file_name
    extracted = _extract_version_marker(stem.strip())
    if extracted is None:
        return None

    family, version_key, raw_marker = extracted
    return DocumentVersionInfo(
        doc_family=family,
        version_key=version_key,
        raw_marker=raw_marker,
        is_periodic=False,
    )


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
    part_index: int = 0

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
                filename=self.metadata.filename if self.metadata else "",
                content_type=self.metadata.content_type if self.metadata else "",
                file_size=self.metadata.file_size if self.metadata else 0,
                scraped_at=self.metadata.scraped_at if self.metadata else "",
                creation_date=self.metadata.creation_date if self.metadata else "",
                modification_date=self.metadata.modification_date if self.metadata else "",
                resource_location=(
                    self.metadata.resource_location if self.metadata else target_url
                ),
                duration_seconds=self.metadata.duration_seconds if self.metadata else 0,
                file_format=self.metadata.file_format if self.metadata else "",
                origin_provider=self.metadata.origin_provider if self.metadata else "",
                origin_uri=self.metadata.origin_uri if self.metadata else "",
                tags=self.metadata.tags if self.metadata else (),
                origin_group=self.metadata.origin_group if self.metadata else "",
                ocr_applied=self.metadata.ocr_applied if self.metadata else False,
                transcription_tier=self.metadata.transcription_tier if self.metadata else "",
                jit_fallback_notice=self.metadata.jit_fallback_notice if self.metadata else "",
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


@dataclass(frozen=True)
class SourceCapacityMetric:
    """Capacity usage and sizing metric for an individual source or consolidated bundle."""

    source_id: str
    title: str
    word_count: int
    byte_size: int
    capacity_limit_words: int
    capacity_used_pct: float
    remaining_capacity_words: int

    @classmethod
    def from_document(
        cls,
        doc: SourceDocument | ConsolidatedSource,
        capacity_limit_words: int = 500_000,
    ) -> Self:
        """Compute capacity metrics from a SourceDocument or ConsolidatedSource."""
        source_id = getattr(doc, "id", "") or getattr(doc, "source_id", "")
        title = getattr(doc, "title", "") or source_id
        content = getattr(doc, "content", "")
        byte_size = len(content.encode("utf-8"))
        word_count = doc.word_count if hasattr(doc, "word_count") else len(content.split())

        if capacity_limit_words > 0:
            capacity_used_pct = round((word_count / capacity_limit_words) * 100.0, 2)
            remaining_capacity_words = max(0, capacity_limit_words - word_count)
        else:
            capacity_used_pct = 0.0
            remaining_capacity_words = 0

        return cls(
            source_id=source_id,
            title=title,
            word_count=word_count,
            byte_size=byte_size,
            capacity_limit_words=capacity_limit_words,
            capacity_used_pct=capacity_used_pct,
            remaining_capacity_words=remaining_capacity_words,
        )


@dataclass(frozen=True)
class MutationMetrics:
    """Metrics tracking addition, update, and deletion counts during source mutation."""

    added_count: int = 0
    updated_count: int = 0
    deleted_count: int = 0
    unchanged_skipped_count: int = 0
    superseded_skipped_count: int = 0
    unextractable_preserved_count: int = 0


WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)
FORBIDDEN_SLUG_CHARS_REGEX = re.compile(r'[\\/:*?"<>|\s]+')
COLLAPSE_UNDERSCORES_REGEX = re.compile(r"_+")


def sanitize_notebook_slug(name: str) -> str:
    """Return an ASCII-normalized, lowercase, Windows/POSIX-safe directory slug.

    Normalizes Unicode via NFKD to ASCII, lowercases, replaces [\\/:*?"<>|\\s]+
    with an underscore, collapses duplicate underscores, strips leading/trailing
    dots and underscores, prefixes 'nb_' for Windows reserved device names, and
    falls back to 'default_notebook' if the resulting slug is empty.
    """
    if not name:
        return "default_notebook"

    slug = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = slug.lower()
    slug = FORBIDDEN_SLUG_CHARS_REGEX.sub("_", slug)
    slug = COLLAPSE_UNDERSCORES_REGEX.sub("_", slug)
    slug = slug.strip("._")

    if not slug:
        return "default_notebook"

    base = slug.split(".")[0]
    if base in WINDOWS_RESERVED_NAMES:
        slug = f"nb_{slug}"

    return slug


def resolve_notebook_dir(root_dir: Path | str, notebook_name: str) -> Path:
    """Resolve and validate a per-notebook directory under <root_dir>/notebooks/<slug>/.

    Raises ValidationError if notebook_name contains path traversal attempts
    or if the resolved directory escapes <root_dir>/notebooks/.
    """
    normalized_segments = notebook_name.replace("\\", "/").split("/")
    if any(segment == ".." for segment in normalized_segments):
        msg = f"Path traversal detected in notebook name: {notebook_name!r}"
        raise ValidationError(msg)

    slug = sanitize_notebook_slug(notebook_name)
    root_path = Path(root_dir).resolve()
    base_dir = root_path / "notebooks"
    resolved = (base_dir / slug).resolve()

    try:
        is_rel = resolved.is_relative_to(base_dir)
    except ValueError as err:
        msg = f"Notebook directory {resolved} escapes root {root_path}"
        raise ValidationError(msg) from err

    if not is_rel:
        msg = f"Notebook directory {resolved} escapes root {root_path}"
        raise ValidationError(msg)

    return resolved


@dataclass(frozen=True)
class NotebookPathLayout:
    """Canonical disk paths layout for a single notebook session."""

    notebook_slug: str
    workspace_dir: Path
    notebook_dir: Path
    state_file: Path
    vault_dir: Path | None = None

    @classmethod
    def from_workspace(
        cls,
        notebook_name: str,
        workspace_dir: Path | str,
        state_dir: Path | str | None = None,
        vault_root: Path | str | None = None,
    ) -> Self:
        """Construct canonical notebook paths from workspace and optional state/vault roots."""
        ws_path = Path(workspace_dir).resolve()
        nb_dir = resolve_notebook_dir(ws_path, notebook_name)
        slug = sanitize_notebook_slug(notebook_name)

        if state_dir is not None:
            st_path = Path(state_dir).resolve()
            st_nb_dir = resolve_notebook_dir(st_path, notebook_name)
            state_file = st_nb_dir / "state.json"
        else:
            state_file = nb_dir / "state.json"

        v_dir: Path | None = None
        if vault_root is not None:
            v_dir = Path(vault_root).resolve() / slug

        return cls(
            notebook_slug=slug,
            workspace_dir=ws_path,
            notebook_dir=nb_dir,
            state_file=state_file,
            vault_dir=v_dir,
        )


@dataclass(frozen=True)
class SourceLibraryEntry:
    """Domain record representing an indexed uncompacted Markdown source document."""

    source_id: str
    title: str
    path: Path
    content_hash: str
    logical_hash: str
    original_timestamp: str
    processed_timestamp: str
    original_source_location: str
    original_content_type: str
    author: str
    tags: tuple[str, ...]
    linked_notebooks: tuple[str, ...]
    word_count: int
    origin_provider: str = ""
    origin_uri: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.tags, list):
            object.__setattr__(self, "tags", tuple(self.tags))
        if isinstance(self.linked_notebooks, list):
            object.__setattr__(self, "linked_notebooks", tuple(self.linked_notebooks))


@dataclass(frozen=True)
class BlobMetadataRecord:
    """Sidecar metadata record associated with a content-addressed body blob."""

    sha256: str
    title: str
    metadata: dict[str, Any]
