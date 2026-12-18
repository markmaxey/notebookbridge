"""BDD step definitions for Feature 36.1: Target-Agnostic Source Library and Ledger."""

import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, OriginProviderKind, SourceDocument
from notebookbridge.services.source_library import (
    SourceLibraryService,
    validate_library_folder_name,
)
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    TargetLinkRecord,
)

FEATURE_FILE = "../../features/core_domain/target_agnostic_ledger.feature"


@scenario(
    FEATURE_FILE,
    "Persist sources into user Library Folder without per-notebook disk folders",
)
def test_persist_sources_into_user_library_folder() -> None:
    """Scenario: Persist sources into user Library Folder without per-notebook disk folders."""


@scenario(
    FEATURE_FILE,
    "Track origin provenance and multi-target usage across NotebookLM, Obsidian, AnythingLLM, "
    "and Local RAG",
)
def test_track_origin_provenance_and_multi_target_usage() -> None:
    """Scenario: Track origin provenance and multi-target usage across targets."""


@scenario(
    FEATURE_FILE,
    "Migrate legacy per-notebook directories to target-agnostic folders on first run",
)
def test_migrate_legacy_per_notebook_directories() -> None:
    """Scenario: Migrate legacy per-notebook directories to target-agnostic folders on first run."""


# --- Scenario 1 Steps ---


@given("a clean Source Library workspace directory", target_fixture="context")
def given_clean_workspace(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    service = SourceLibraryService()
    return {"workspace": ws, "service": service}


@when(
    'a user saves extracted documents with an optional Library Folder "research/ai" or blank root'
)
def when_user_saves_documents_with_library_folder(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    ws: Path = context["workspace"]

    doc1 = SourceDocument(
        id="doc-ai-1",
        title="AI Overview",
        content="Overview of artificial intelligence.",
        metadata=ContextMetadata(
            title="AI Overview",
            origin_provider="local",
            origin_uri="local://ai_overview.md",
        ),
    )
    doc2 = SourceDocument(
        id="doc-root-1",
        title="Root Note",
        content="General notes in root folder.",
        metadata=ContextMetadata(
            title="Root Note",
            origin_provider="web",
            origin_uri="https://example.com/root",
        ),
    )

    path1 = service.write_source(doc1, ws, relative_subdir="research/ai")
    path2 = service.write_source(doc2, ws, relative_subdir="")

    context["doc1"] = doc1
    context["doc2"] = doc2
    context["path1"] = path1
    context["path2"] = path2


@then("SourceLibraryService writes the Markdown files directly under the chosen Library Folder")
def then_markdown_files_written_directly(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    ws: Path = context["workspace"]
    path1: Path = context["path1"]
    path2: Path = context["path2"]

    assert path1.exists()
    assert path1.is_relative_to(ws / "research" / "ai")
    assert path2.exists()
    assert path2.is_relative_to(ws)
    assert path2.parent == ws

    # Test list_library_folders
    folders = service.list_library_folders(ws)
    assert "research/ai" in folders or "research" in folders


@then('no "notebooks/<slug>" directory is created on disk')
def then_no_notebooks_slug_directory(context: dict[str, Any]) -> None:
    ws: Path = context["workspace"]
    notebooks_dir = ws / "notebooks"
    assert not notebooks_dir.exists()


@then("invalid folder characters raise ValidationError with a plain-English path message")
def then_invalid_folder_characters_raise_validation_error(context: dict[str, Any]) -> None:
    service: SourceLibraryService = context["service"]
    ws: Path = context["workspace"]
    doc1: SourceDocument = context["doc1"]

    invalid_names = [
        "../bad",
        "bad:dir",
        "invalid<name>",
        'quote"dir',
        "pipe|name",
        "star*name",
        "question?name",
    ]
    for bad in invalid_names:
        with pytest.raises(ValidationError, match="Folder name contains unsupported characters"):
            validate_library_folder_name(bad)

        with pytest.raises(ValidationError, match="Folder name contains unsupported characters"):
            service.write_source(doc1, ws, relative_subdir=bad)


# --- Scenario 2 Steps ---


@given(
    "a SourceDocument ingested with origin_provider "
    '"gdrive" and origin_uri "https://drive.google.com/file/d/123"',
    target_fixture="multi_target_context",
)
def given_source_document_with_origin(tmp_path: Path) -> dict[str, Any]:
    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    ledger_service = SyncLedgerService(state_dir)

    doc = SourceDocument(
        id="doc-gdrive-1",
        title="GDrive Design Spec",
        content="Design specification hosted on Google Drive.",
        metadata=ContextMetadata(
            title="GDrive Design Spec",
            origin_provider=OriginProviderKind.GDRIVE,
            origin_uri="https://drive.google.com/file/d/123",
        ),
        part_index=0,
    )
    return {
        "state_dir": state_dir,
        "ledger_service": ledger_service,
        "doc": doc,
    }


@when("the source is synced to Google NotebookLM, Obsidian, AnythingLLM, and Local RAG")
def when_source_synced_to_four_targets(multi_target_context: dict[str, Any]) -> None:
    ledger_service: SyncLedgerService = multi_target_context["ledger_service"]
    doc: SourceDocument = multi_target_context["doc"]

    entries = [
        SyncLedgerEntry(
            source_id=doc.id,
            part_index=doc.part_index,
            title=doc.title,
            content_hash=doc.content_hash.hash_value if doc.content_hash else "",
            logical_hash=doc.content_hash.hash_value if doc.content_hash else "",
            target_type="notebooklm",
            notebook_slug="research-notebook",
            target_destination_id="nb-123",
            target_destination_name="Research Notebook",
            origin_provider=str(doc.metadata.origin_provider),
            origin_uri=doc.metadata.origin_uri,
            sync_direction="push",
            last_synced_at="2026-12-18T10:00:00Z",
        ),
        SyncLedgerEntry(
            source_id=doc.id,
            part_index=doc.part_index,
            title=doc.title,
            content_hash=doc.content_hash.hash_value if doc.content_hash else "",
            logical_hash=doc.content_hash.hash_value if doc.content_hash else "",
            target_type="obsidian",
            notebook_slug="vault-notes",
            target_destination_id="vault-notes",
            target_destination_name="Vault Notes",
            origin_provider=str(doc.metadata.origin_provider),
            origin_uri=doc.metadata.origin_uri,
            sync_direction="push",
            last_synced_at="2026-12-18T10:05:00Z",
        ),
        SyncLedgerEntry(
            source_id=doc.id,
            part_index=doc.part_index,
            title=doc.title,
            content_hash=doc.content_hash.hash_value if doc.content_hash else "",
            logical_hash=doc.content_hash.hash_value if doc.content_hash else "",
            target_type="anythingllm",
            notebook_slug="ai-workspace",
            target_destination_id="ws-456",
            target_destination_name="AI Workspace",
            origin_provider=str(doc.metadata.origin_provider),
            origin_uri=doc.metadata.origin_uri,
            sync_direction="push",
            last_synced_at="2026-12-18T10:10:00Z",
        ),
        SyncLedgerEntry(
            source_id=doc.id,
            part_index=doc.part_index,
            title=doc.title,
            content_hash=doc.content_hash.hash_value if doc.content_hash else "",
            logical_hash=doc.content_hash.hash_value if doc.content_hash else "",
            target_type="local_rag",
            notebook_slug="local-kb",
            target_destination_id="kb-789",
            target_destination_name="Local Knowledge Base",
            origin_provider=str(doc.metadata.origin_provider),
            origin_uri=doc.metadata.origin_uri,
            sync_direction="push",
            last_synced_at="2026-12-18T10:15:00Z",
        ),
    ]

    for entry in entries:
        ledger_service.commit_export_mapping(
            notebook_slug=entry.notebook_slug,
            target_type=entry.target_type,
            entries=[entry],
        )


@then("SyncLedgerService persists schema_version 2 entries in sync_ledger.json")
def then_sync_ledger_persists_schema_version_2(multi_target_context: dict[str, Any]) -> None:
    ledger_service: SyncLedgerService = multi_target_context["ledger_service"]
    state_dir: Path = multi_target_context["state_dir"]

    ledger_path = state_dir / "sync_ledger.json"
    assert ledger_path.exists()

    raw_data = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert raw_data.get("schema_version") == 2

    ledger = ledger_service.load_ledger()
    assert ledger.schema_version == 2

    # Verify v1 fallback
    v1_data = {
        "schema_version": 1,
        "entries": {
            "v1_key": {
                "source_id": "doc-v1",
                "part_index": 0,
                "title": "V1 Doc",
                "content_hash": "a" * 64,
                "logical_hash": "a" * 64,
                "target_type": "notebooklm",
                "notebook_slug": "legacy-slug",
            }
        },
        "bundles": {},
    }
    v1_file = state_dir / "v1_test_ledger.json"
    v1_file.write_text(json.dumps(v1_data), encoding="utf-8")
    v1_service = SyncLedgerService(state_dir)
    v1_service.ledger_file = v1_file
    v1_ledger = v1_service.load_ledger()
    v1_entry = v1_ledger.entries["v1_key"]
    assert v1_entry.target_destination_id == "legacy-slug"
    assert v1_entry.target_destination_name == "legacy-slug"
    assert v1_entry.origin_provider == "local"
    assert v1_entry.sync_direction == "push"


@then(
    "get_linked_targets returns all four active target destinations "
    "with origin provenance and sync_direction"
)
def then_get_linked_targets_returns_four_targets(multi_target_context: dict[str, Any]) -> None:
    ledger_service: SyncLedgerService = multi_target_context["ledger_service"]
    doc: SourceDocument = multi_target_context["doc"]

    targets = ledger_service.get_linked_targets(doc.id)
    assert len(targets) == 4

    types = {t.target_type for t in targets}
    assert types == {"notebooklm", "obsidian", "anythingllm", "local_rag"}

    for target in targets:
        assert isinstance(target, TargetLinkRecord)
        assert target.origin_provider == "gdrive"
        assert target.origin_uri == "https://drive.google.com/file/d/123"
        assert target.sync_direction == "push"
        assert target.target_destination_id != ""
        assert target.target_destination_name != ""
        assert target.last_synced_at.startswith("2026-12-18")


# --- Scenario 3 Steps ---


@given(
    'a workspace containing legacy files under "notebooks/bible-study/notes.md"',
    target_fixture="migration_context",
)
def given_workspace_with_legacy_files(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "legacy_ws"
    ws.mkdir(parents=True, exist_ok=True)
    legacy_dir = ws / "notebooks" / "bible-study"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    note_file = legacy_dir / "notes.md"
    note_content = (
        "---\nsource_id: notes-1\ntitle: Bible Study Notes\n---\nNotes on Genesis and Exodus."
    )
    note_file.write_text(note_content, encoding="utf-8")

    state_dir = ws / ".state"
    state_dir.mkdir(parents=True, exist_ok=True)
    ledger_service = SyncLedgerService(state_dir)
    service = SourceLibraryService()

    return {
        "workspace": ws,
        "legacy_file": note_file,
        "service": service,
        "ledger_service": ledger_service,
    }


@when("SourceLibraryService runs migrate_legacy_notebook_dirs with SyncLedgerService")
def when_run_migrate_legacy_notebook_dirs(migration_context: dict[str, Any]) -> None:
    service: SourceLibraryService = migration_context["service"]
    ws: Path = migration_context["workspace"]
    ledger_service: SyncLedgerService = migration_context["ledger_service"]

    migrated_count = service.migrate_legacy_notebook_dirs(ws, ledger_service)
    migration_context["migrated_count"] = migrated_count


@then(
    'the Markdown source is moved safely under "imported/bible-study/" '
    "without duplicating identical hashes"
)
def then_source_moved_safely(migration_context: dict[str, Any]) -> None:
    ws: Path = migration_context["workspace"]
    service: SourceLibraryService = migration_context["service"]
    ledger_service: SyncLedgerService = migration_context["ledger_service"]

    target_file = ws / "imported" / "bible-study" / "notes.md"
    legacy_file = ws / "notebooks" / "bible-study" / "notes.md"

    assert target_file.exists()
    assert not legacy_file.exists()

    # Second migration run should not duplicate or migrate anything
    second_count = service.migrate_legacy_notebook_dirs(ws, ledger_service)
    assert second_count == 0


@then("sync_ledger.json records the migrated target linkage and returns the migrated file count")
def then_sync_ledger_records_migrated_linkage(migration_context: dict[str, Any]) -> None:
    assert migration_context["migrated_count"] == 1

    ledger_service: SyncLedgerService = migration_context["ledger_service"]
    targets = ledger_service.get_linked_targets("notes-1")
    assert len(targets) >= 1
    t = targets[0]
    assert t.target_destination_id == "bible-study"
    assert t.target_destination_name == "bible-study"
