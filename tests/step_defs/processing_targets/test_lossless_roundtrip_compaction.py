"""pytest-bdd step definitions for Feature 36.2 Lossless Compaction Framing & Round-Trip."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import CompactionIntegrityError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.services.consolidation import ConsolidationService, LosslessBundleCodec
from notebookbridge.services.notebook_compaction import (
    MAX_BUNDLE_WORD_LIMIT,
    CompactionDiffSummary,
    LosslessVerificationReport,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.notebook_sync_coordinator import (
    ExportTargetRequest,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

FEATURE_FILE = "../../features/processing_targets/lossless_roundtrip_compaction.feature"


class FakeTargetProvider(TargetProvider):
    """Mock target provider recording uploaded documents."""

    def __init__(self) -> None:
        self.ensured_notebooks: list[str] = []
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []

    def ensure_notebook_exists(self, notebook_name: str) -> str:
        self.ensured_notebooks.append(notebook_name)
        return f"nb_{notebook_name}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_docs.append((notebook_id, document))
        return f"remote_{document.id}"


@scenario(
    FEATURE_FILE,
    "Assert compacted bundle preserves all input content and metadata prior to upload",
)
def test_lossless_bundle_framing_preserves_content_pre_upload() -> None:
    """Scenario: Assert compacted bundle preserves all content and metadata prior to upload."""


@scenario(
    FEATURE_FILE,
    "Round-trip compact and uncompact restores original source content and metadata verbatim",
)
def test_roundtrip_compact_and_uncompact_restores_verbatim() -> None:
    """Scenario: Round-trip compact and uncompact restores original content verbatim."""


@scenario(
    FEATURE_FILE,
    "Lossless export of oversized document preserves whitespace and round-trips to a single source",
)
def test_lossless_coordinator_export_oversized_preserves_whitespace() -> None:
    """Scenario: Coordinator lossless export avoids lossy pre-splitting on oversized docs."""


# Fixtures
@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1 steps
@given(
    "multiple SourceDocuments with distinct YAML metadata, code blocks, and indentation",
    target_fixture="context",
)
def given_multiple_documents_with_distinct_metadata(context: dict[str, Any]) -> dict[str, Any]:
    doc1_content = (
        "# Python Architecture Guide\n\n"
        "Here is sample indented python code:\n\n"
        "```python\n"
        "def compute_metrics(items: list[int]) -> dict[str, float]:\n"
        "    total = sum(items)\n"
        "    if not items:\n"
        "        return {'avg': 0.0, 'total': 0.0}\n"
        "    return {\n"
        "        'avg': total / len(items),\n"
        "        'total': float(total),\n"
        "    }\n"
        "```\n\n"
        "  - Indented item 1\n"
        "    - Sub-item with exact 4-space indent\n"
        "  - Indented item 2\n"
    )

    doc2_content = (
        "## Domain Specifications\n\n"
        "> Blockquote with exact \"quotes\" and 'single' quotes.\n\n"
        "Paragraph with trailing spaces.    \n"
        "<!-- inline html comment -->\n"
        "Final paragraph line."
    )

    meta1 = ContextMetadata(
        source_url="https://example.com/guide.md",
        title="Python Architecture Guide",
        author="Developer Alice",
        creation_date="2026-03-01T10:00:00Z",
        modification_date="2026-03-02T12:00:00Z",
        file_format="text/markdown",
        origin_provider="github",
        origin_uri="git@github.com:markmaxey/notebookbridge.git",
        resource_location="https://example.com/guide.md",
    )

    meta2 = ContextMetadata(
        source_url="https://example.com/spec.md",
        title="Domain Specifications",
        author="Architect Bob",
        creation_date="2026-03-05T08:30:00Z",
        modification_date="2026-03-06T09:45:00Z",
        file_format="text/x-markdown",
        duration_seconds=360,
        origin_provider="obsidian",
        origin_uri="obsidian://vault/specs",
        resource_location="specs/domain.md",
    )

    doc1 = SourceDocument(
        id="guide_doc_1",
        title="Python Architecture Guide",
        content=doc1_content,
        metadata=meta1,
    )
    doc2 = SourceDocument(
        id="spec_doc_2",
        title="Domain Specifications",
        content=doc2_content,
        metadata=meta2,
    )

    context["input_docs"] = [doc1, doc2]
    context["target_provider"] = FakeTargetProvider()
    context["engine"] = SingleNotebookCompactionEngine()
    return context


@when("SingleNotebookCompactionEngine compacts the documents with lossless framing")
def when_engine_compacts_lossless(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    docs: list[SourceDocument] = context["input_docs"]
    provider: FakeTargetProvider = context["target_provider"]
    archive_dir = tmp_path / "archives"

    result = engine.compact_notebook(
        notebook_name="EngineeringDocs",
        sources=docs,
        target_provider=provider,
        dry_run=False,
        archive_dir=archive_dir,
        lossless=True,
    )
    context["result"] = result


@then("verify_lossless_roundtrip passes prior to remote upload")
def then_verify_lossless_roundtrip_passes(context: dict[str, Any]) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    docs: list[SourceDocument] = context["input_docs"]
    result = context["result"]
    provider: FakeTargetProvider = context["target_provider"]

    report: LosslessVerificationReport = engine.verify_lossless_roundtrip(
        docs, result.consolidated_sources
    )
    assert report.passed is True
    assert report.input_count == len(docs)
    assert report.uncompacted_count == len(docs)
    assert not report.mismatched_source_ids
    assert not report.errors

    # Verify upload was reached
    assert result.remote_synced is True
    assert len(provider.uploaded_docs) == len(result.consolidated_sources)
    assert all(isinstance(d, CompactionDiffSummary) for d in result.diff_summaries)


@then(
    "a deliberately truncated or altered bundle raises CompactionIntegrityError and "
    "blocks remote upload"
)
def then_corrupted_bundle_raises_and_blocks_upload(context: dict[str, Any], tmp_path: Path) -> None:
    engine: SingleNotebookCompactionEngine = context["engine"]
    docs: list[SourceDocument] = context["input_docs"]
    result = context["result"]

    # 1. Truncated bundle raises CompactionIntegrityError
    truncated_bundles = [
        ConsolidatedSource(
            id=b.id,
            title=b.title,
            content=b.content[: len(b.content) // 2],
            source_ids=b.source_ids,
        )
        for b in result.consolidated_sources
    ]
    with pytest.raises(CompactionIntegrityError):
        engine.verify_lossless_roundtrip(docs, truncated_bundles, raise_on_error=True)

    # 2. Tampered content inside bundle raises CompactionIntegrityError due to hash mismatch
    orig_content = result.consolidated_sources[0].content
    tampered_content = orig_content.replace("items: list[int]", "items: list[str]")
    tampered_bundles = [
        ConsolidatedSource(
            id=result.consolidated_sources[0].id,
            title=result.consolidated_sources[0].title,
            content=tampered_content,
            source_ids=result.consolidated_sources[0].source_ids,
        )
    ]
    with pytest.raises(CompactionIntegrityError):
        engine.verify_lossless_roundtrip(docs, tampered_bundles, raise_on_error=True)

    # 3. Verify upload is blocked when integrity check fails during compact_notebook
    failing_provider = FakeTargetProvider()
    archive_dir = tmp_path / "archives_fail"

    class CorruptingConsolidationService(ConsolidationService):
        def consolidate(self, *args: Any, **kwargs: Any) -> list[ConsolidatedSource]:
            clean_bundles = super().consolidate(*args, **kwargs)
            return [
                ConsolidatedSource(
                    id=clean_bundles[0].id,
                    title=clean_bundles[0].title,
                    content=clean_bundles[0].content + "\nCorrupted Line",
                    source_ids=clean_bundles[0].source_ids,
                )
            ]

    bad_engine = SingleNotebookCompactionEngine(
        consolidation_service=CorruptingConsolidationService()
    )
    with pytest.raises(CompactionIntegrityError):
        bad_engine.compact_notebook(
            notebook_name="FailingNotebook",
            sources=docs,
            target_provider=failing_provider,
            dry_run=False,
            archive_dir=archive_dir,
            lossless=True,
        )
    assert len(failing_provider.uploaded_docs) == 0, "Upload must be blocked on error!"


# Scenario 2 steps
@given(
    "SourceDocuments including an oversized document exceeding MAX_BUNDLE_WORD_LIMIT",
    target_fixture="context",
)
def given_oversized_source_documents(context: dict[str, Any]) -> dict[str, Any]:
    # Build oversized document: 450_010 words split across two paragraphs
    p1_words = ["alpha"] * 225_005
    p2_words = ["beta"] * 225_005
    oversized_content = " ".join(p1_words) + "\n\n" + " ".join(p2_words)

    oversized_doc = SourceDocument(
        id="oversized_doc_1",
        title="Oversized Research Corpus",
        content=oversized_content,
        metadata=ContextMetadata(
            source_url="https://example.com/huge_corpus.txt",
            title="Oversized Research Corpus",
            author="Research Lead",
            creation_date="2026-02-15T00:00:00Z",
            file_format="text/plain",
            origin_provider="local",
            origin_uri="file:///data/huge_corpus.txt",
        ),
    )

    normal_content = (
        "# Accompanying Notes\n\n"
        "Small document accompanying the oversized corpus.\n\n"
        "```python\n"
        "print('Hello world!')\n"
        "```\n"
    )
    normal_doc = SourceDocument(
        id="normal_doc_2",
        title="Accompanying Notes",
        content=normal_content,
        metadata=ContextMetadata(
            source_url="https://example.com/notes.md",
            title="Accompanying Notes",
            author="Assistant Analyst",
            creation_date="2026-02-16T10:00:00Z",
            file_format="text/markdown",
            origin_provider="local",
            origin_uri="file:///data/notes.md",
        ),
    )

    context["documents"] = [oversized_doc, normal_doc]
    return context


@when(
    "ConsolidationService compacts the documents into LosslessBundleCodec bundles "
    "and calls uncompact",
    target_fixture="context",
)
def when_consolidation_compacts_and_uncompacts(context: dict[str, Any]) -> dict[str, Any]:
    service = ConsolidationService(default_max_words=MAX_BUNDLE_WORD_LIMIT)
    docs: list[SourceDocument] = context["documents"]

    # Verify codec directly
    packed_doc = LosslessBundleCodec.pack_document(docs[1])
    assert "<!-- nb-source:start id=" in packed_doc
    split_chunks = LosslessBundleCodec.split_preserving_text(docs[0].content, MAX_BUNDLE_WORD_LIMIT)
    assert len(split_chunks) >= 2
    assert "".join(split_chunks) == docs[0].content

    bundles = service.consolidate(
        documents=docs,
        notebook_name="ArchiveNotebook",
        lossless=True,
    )
    context["bundles"] = bundles

    # Must produce multiple bundles since oversized document exceeds MAX_BUNDLE_WORD_LIMIT
    assert len(bundles) >= 2

    # Uncompact from sequence of ConsolidatedSource
    restored_docs = service.uncompact(bundles)
    context["restored_docs"] = restored_docs

    # Also test that uncompact handles single string bundles input for a single-part bundle
    single_bundle_restored = service.uncompact(bundles[-1].content)
    assert len(single_bundle_restored) == 1
    assert single_bundle_restored[0].id == "normal_doc_2"

    # And a single bundle string containing only partial parts raises CompactionIntegrityError
    with pytest.raises(CompactionIntegrityError):
        service.uncompact(bundles[0].content)

    return context


@then(
    "uncompact restores every SourceDocument's content and YAML metadata verbatim "
    "ordered by part_index"
)
def then_uncompact_restores_verbatim(context: dict[str, Any]) -> None:
    original_docs: list[SourceDocument] = context["documents"]
    restored_docs: list[SourceDocument] = context["restored_docs"]

    assert len(restored_docs) == len(original_docs)
    restored_map = {d.id: d for d in restored_docs}

    for orig in original_docs:
        assert orig.id in restored_map
        restored = restored_map[orig.id]

        # Exact byte-for-byte content identity
        assert restored.content == orig.content
        assert len(restored.content) == len(orig.content)
        assert restored.word_count == orig.word_count

        # Metadata identity
        assert restored.title == orig.title
        assert restored.metadata.title == orig.metadata.title
        assert restored.metadata.author == orig.metadata.author
        assert restored.metadata.source_url == orig.metadata.source_url
        assert restored.metadata.origin_provider == orig.metadata.origin_provider
        assert restored.metadata.origin_uri == orig.metadata.origin_uri

        # Hash identity
        assert orig.content_hash is not None
        assert restored.content_hash is not None
        assert isinstance(restored.content_hash, ContentHash)
        assert restored.content_hash.hash_value == orig.content_hash.hash_value


@given("an oversized SourceDocument with indented code blocks exceeding the configured max_words")
def given_oversized_indented_doc_for_coordinator(context: dict[str, Any], tmp_path: Path) -> None:
    code_block = (
        "```python\n"
        "def compute_metrics(items):\n"
        "    total = 0\n"
        "    for item in items:\n"
        "        total += item\n"
        "    return total\n"
        "```\n\n"
    )
    filler_words = " ".join(f"token{i}" for i in range(90))
    indented_content = (
        f"{code_block}\tIndented\tline\twith\ttabs.\n\n{filler_words}\n    trailing indent\n"
    )
    doc = SourceDocument(
        id="oversized_indented_doc",
        title="Oversized Indented Spec",
        content=indented_content,
        metadata=ContextMetadata(
            source_url="https://example.com/oversized-indented",
            title="Oversized Indented Spec",
            author="Engineer",
            filename="oversized_indented_doc.md",
            content_type="text/markdown",
            resource_location="https://example.com/oversized-indented",
        ),
        content_hash=ContentHash.from_payload(indented_content),
    )
    context["oversized_coord_doc"] = doc
    context["oversized_ws_dir"] = tmp_path / "ws"
    context["oversized_state_dir"] = tmp_path / "state"


@when("NotebookSyncCoordinator exports the document with lossless enabled")
def when_coordinator_exports_oversized_lossless(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["oversized_coord_doc"]
    ws_dir: Path = context["oversized_ws_dir"]
    state_dir: Path = context["oversized_state_dir"]
    ws_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    provider = FakeTargetProvider()
    ledger_svc = SyncLedgerService(state_dir)
    coordinator = NotebookSyncCoordinator(
        library_service=SourceLibraryService(),
        ledger_service=ledger_svc,
    )
    batch_res = coordinator.execute_export(
        sources=[doc],
        targets=[
            ExportTargetRequest(
                target_type="notebooklm",
                notebook_slug="oversized-nb",
                notebook_name="Oversized NB",
                provider=provider,
            )
        ],
        workspace_dir=ws_dir,
        max_words=40,
        lossless=True,
    )
    context["oversized_batch_res"] = batch_res
    context["oversized_provider"] = provider
    context["oversized_ledger"] = ledger_svc.load_ledger()


@then(
    "uploaded lossless bundles preserve indentation verbatim and uncompact back to a "
    "single SourceDocument"
)
def then_oversized_lossless_export_roundtrips_single_doc(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["oversized_coord_doc"]
    batch_res = context["oversized_batch_res"]
    provider: FakeTargetProvider = context["oversized_provider"]
    ledger = context["oversized_ledger"]

    assert "oversized-nb" in batch_res.succeeded_targets
    assert len(provider.uploaded_docs) >= 2

    part_indices = sorted(
        entry.part_index for entry in ledger.entries.values() if entry.source_id == doc.id
    )
    assert part_indices == list(range(len(provider.uploaded_docs)))

    restored = ConsolidationService().uncompact(
        [uploaded.content for _, uploaded in provider.uploaded_docs]
    )
    assert len(restored) == 1
    assert restored[0].id == doc.id
    assert restored[0].title == doc.title
    assert restored[0].content == doc.content
