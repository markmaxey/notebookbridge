"""Single-Notebook Resource Compaction Engine."""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ConsolidatedSource, SourceDocument
from notebookbridge.domain.state import StateRepository
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.pruning_service import DEFAULT_BOILERPLATE_PATTERNS
from notebookbridge.services.redundancy_pruning import RedundancyPruningService

logger = logging.getLogger(__name__)


@dataclass
class CompactionResult:
    """Dataclass storing statistics and output of a notebook compaction run."""

    notebook_name: str
    original_word_count: int
    compacted_word_count: int
    word_count_savings: int
    original_source_count: int
    compacted_bundle_count: int
    bundle_count_reduction: int
    changes_needed: bool
    is_optimal: bool
    backup_path: Path | None = None
    consolidated_sources: list[ConsolidatedSource] = field(default_factory=list)
    remote_synced: bool = False
    state_updated: bool = False


class SingleNotebookCompactionEngine:
    """Engine for compacting single-notebook resources.

    Strips web layout boilerplate noise and paragraph redundancy across sources,
    re-bundles remaining content into capacity-optimized consolidated sources,
    creates local timestamped backups prior to remote modification, and syncs
    results to a target provider.
    """

    def __init__(
        self,
        consolidation_service: ConsolidationService | None = None,
        redundancy_service: RedundancyPruningService | None = None,
        boilerplate_filter: BoilerplateFilter | None = None,
        state_repository: StateRepository | None = None,
        call_log: list[str] | None = None,
    ) -> None:
        self.consolidation_service = consolidation_service or ConsolidationService()
        self.redundancy_service = redundancy_service or RedundancyPruningService()
        self.boilerplate_filter = boilerplate_filter or BoilerplateFilter()
        self.state_repository: StateRepository | None = state_repository
        self.call_log: list[str] | None = call_log
        self._notebooks: dict[str, list[SourceDocument]] = {}

    def register_notebook(self, notebook_name: str, sources: Sequence[SourceDocument]) -> None:
        """Register or update source documents for a notebook in local memory."""
        self._notebooks[notebook_name] = list(sources)

    def get_notebook_sources(self, notebook_name: str) -> list[SourceDocument]:
        """Retrieve registered source documents for a notebook."""
        return self._notebooks.get(notebook_name, [])

    def strip_boilerplate(self, content: str) -> str:
        """Strip HTML structure, web layout clutter, and boilerplate noise from content."""
        if not content or not content.strip():
            return ""

        cleaned = content
        if "<" in cleaned and ">" in cleaned:
            cleaned = self.boilerplate_filter.clean_html(cleaned)

        lines = cleaned.splitlines()
        retained: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                retained.append("")
                continue
            if any(pat.search(stripped) for pat in DEFAULT_BOILERPLATE_PATTERNS):
                continue
            if re.match(
                r"^(nav|footer|header|sidebar|navigation|cookie policy|"
                r"privacy policy|terms of service):?$",
                stripped,
                re.IGNORECASE,
            ):
                continue
            retained.append(line)

        result = "\n".join(retained)
        return re.sub(r"\n{3,}", "\n\n", result).strip()

    def create_local_backup(
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument],
        archive_dir: Path | str,
    ) -> Path:
        """Create a local timestamped backup directory containing original Markdown sources."""
        archive_path = Path(archive_dir)
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        slug_name = re.sub(r"[^\w\s-]", "", notebook_name.lower()).replace(" ", "_")
        backup_dir = archive_path / f"{slug_name}_{timestamp}"
        backup_dir.mkdir(parents=True, exist_ok=True)

        for idx, doc in enumerate(sources, 1):
            doc_id = doc.id or f"source_{idx}"
            file_name = f"{doc_id}.md" if not doc_id.endswith(".md") else doc_id
            file_path = backup_dir / file_name
            header = f"# {doc.title}\n\n" if doc.title and not doc.content.startswith("#") else ""
            file_path.write_text(f"{header}{doc.content}", encoding="utf-8")

        if self.call_log is not None:
            self.call_log.append("local_backup_created")

        return backup_dir

    def compact_notebook(  # noqa: PLR0913
        self,
        notebook_name: str,
        target_provider: TargetProvider | None = None,
        dry_run: bool = False,  # noqa: FBT001, FBT002
        archive_dir: Path | str | None = None,
        sources: Sequence[SourceDocument] | None = None,
        max_words: int | None = None,
    ) -> CompactionResult:
        """Execute single-notebook compaction engine.

        Strips boilerplate and paragraph redundancy, re-bundles into consolidated sources,
        creates local timestamped backups prior to remote modification, and syncs to target.
        """
        input_sources = (
            list(sources) if sources is not None else self._notebooks.get(notebook_name, [])
        )
        if not input_sources:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=0,
                compacted_word_count=0,
                word_count_savings=0,
                original_source_count=0,
                compacted_bundle_count=0,
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
            )

        original_word_count = sum(len(doc.content.split()) for doc in input_sources)
        original_source_count = len(input_sources)

        # Step 1: Strip layout noise and web boilerplate per source
        cleaned_docs: list[SourceDocument] = []
        for doc in input_sources:
            cleaned_content = self.strip_boilerplate(doc.content)
            cleaned_doc = SourceDocument(
                id=doc.id,
                title=doc.title,
                content=cleaned_content,
                metadata=doc.metadata,
                url=doc.url,
            )
            cleaned_docs.append(cleaned_doc)

        # Step 2: Deduplicate redundant paragraphs across documents
        deduped_docs = self.redundancy_service.deduplicate_paragraphs_across_documents(cleaned_docs)

        # Step 3: Re-bundle into capacity-optimized consolidated sources
        consolidated_bundles = self.consolidation_service.consolidate(
            deduped_docs,
            notebook_name=notebook_name,
            max_words=max_words,
        )

        compacted_word_count = sum(len(bundle.content.split()) for bundle in consolidated_bundles)
        compacted_bundle_count = len(consolidated_bundles)

        word_count_savings = max(0, original_word_count - compacted_word_count)
        bundle_count_reduction = max(0, original_source_count - compacted_bundle_count)

        has_content_changes = any(
            doc.content.strip() != deduped.content.strip()
            for doc, deduped in zip(input_sources, deduped_docs, strict=False)
        )

        changes_needed = has_content_changes or word_count_savings > 0 or bundle_count_reduction > 0

        if not changes_needed:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=0,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
            )

        if dry_run:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=word_count_savings,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=bundle_count_reduction,
                changes_needed=True,
                is_optimal=False,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
            )

        # Non-dry-run mode:
        # Create local timestamped backup BEFORE any remote deletion or update
        target_archive_dir = archive_dir or Path("archives")
        backup_path = self.create_local_backup(notebook_name, input_sources, target_archive_dir)

        remote_synced = False
        if target_provider:
            notebook_id = target_provider.ensure_notebook_exists(notebook_name)
            for bundle in consolidated_bundles:
                bundle_doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                target_provider.upload_document(notebook_id, bundle_doc)
            remote_synced = True

        state_updated = False
        if self.state_repository:
            state = self.state_repository.load()
            for bundle in consolidated_bundles:
                hash_val = (
                    bundle.composite_hash.hash_value if bundle.composite_hash else bundle.content
                )
                state.register_source(
                    source_id=bundle.id,
                    content_hash=hash_val,
                    notebooklm_id=notebook_name,
                )
            self.state_repository.save(state)
            state_updated = True

        return CompactionResult(
            notebook_name=notebook_name,
            original_word_count=original_word_count,
            compacted_word_count=compacted_word_count,
            word_count_savings=word_count_savings,
            original_source_count=original_source_count,
            compacted_bundle_count=compacted_bundle_count,
            bundle_count_reduction=bundle_count_reduction,
            changes_needed=True,
            is_optimal=False,
            backup_path=backup_path,
            consolidated_sources=consolidated_bundles,
            remote_synced=remote_synced,
            state_updated=state_updated,
        )


class LocalNotebookExporter:
    """Service for extracting notebook sources to local Markdown files with YAML metadata."""

    def __init__(
        self,
        compaction_engine: SingleNotebookCompactionEngine | None = None,
        target_provider: TargetProvider | None = None,
    ) -> None:
        self.compaction_engine = compaction_engine or SingleNotebookCompactionEngine()
        self.target_provider = target_provider

    def format_yaml_frontmatter(self, doc: SourceDocument) -> str:
        """Render a standardized YAML frontmatter header block for a source document."""
        title = doc.title.replace('"', '\\"') if doc.title else ""
        meta = doc.metadata

        res_loc = (
            getattr(meta, "resource_location", "")
            or getattr(meta, "source_url", "")
            or doc.url
            or ""
        )
        scraped_at = getattr(meta, "scraped_at", "") or getattr(meta, "created_at", "") or ""
        creation_date = getattr(meta, "creation_date", "") or getattr(meta, "date", "") or ""
        modification_date = getattr(meta, "modification_date", "") or ""
        file_format = (
            getattr(meta, "file_format", "") or getattr(meta, "content_type", "") or "text/markdown"
        )

        lines = [
            "---",
            f'title: "{title}"',
            f'id: "{doc.id}"',
            f'resource_location: "{res_loc}"',
            f'scraped_at: "{scraped_at}"',
            f'creation_date: "{creation_date}"',
            f'modification_date: "{modification_date}"',
            f'file_format: "{file_format}"',
            "---",
        ]
        return "\n".join(lines)

    def extract_notebook_sources(
        self,
        notebook_name_or_id: str,
        output_dir: Path | str,
        compact: bool = False,  # noqa: FBT001, FBT002
        max_words: int | None = None,
        sources: Sequence[SourceDocument] | None = None,
    ) -> list[Path]:
        """Extract all sources for a notebook to local disk Markdown files."""
        input_sources: list[SourceDocument] = []
        if sources is not None:
            input_sources = list(sources)
        else:
            input_sources = self.compaction_engine.get_notebook_sources(notebook_name_or_id)

        if not input_sources:
            msg = (
                f"Notebook '{notebook_name_or_id}' contains no source documents or does not exist."
            )
            raise ValidationError(msg)

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        written_files: list[Path] = []

        if compact:
            compaction_res = self.compaction_engine.compact_notebook(
                notebook_name=notebook_name_or_id,
                sources=input_sources,
                dry_run=True,
                max_words=max_words,
            )
            bundles = compaction_res.consolidated_sources
            for idx, bundle in enumerate(bundles, 1):
                bundle_id = bundle.id or f"bundle_{idx}"
                clean_name = re.sub(r"[^\w\s-]", "", bundle_id.lower()).replace(" ", "_")
                file_path = output_path / f"{clean_name}.md"

                doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                yaml_header = self.format_yaml_frontmatter(doc)
                content_header = (
                    f"# {bundle.title}\n\n"
                    if bundle.title and not bundle.content.startswith("#")
                    else ""
                )
                file_path.write_text(
                    f"{yaml_header}\n\n{content_header}{bundle.content}", encoding="utf-8"
                )
                written_files.append(file_path)
        else:
            for idx, doc in enumerate(input_sources, 1):
                doc_id = doc.id or f"source_{idx}"
                clean_name = re.sub(r"[^\w\s-]", "", doc_id.lower()).replace(" ", "_")
                clean_name = clean_name.removesuffix(".md")
                file_path = output_path / f"{clean_name}.md"

                yaml_header = self.format_yaml_frontmatter(doc)
                content_header = (
                    f"# {doc.title}\n\n" if doc.title and not doc.content.startswith("#") else ""
                )
                file_path.write_text(
                    f"{yaml_header}\n\n{content_header}{doc.content}", encoding="utf-8"
                )
                written_files.append(file_path)

        return written_files
