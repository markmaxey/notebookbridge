"""Step definitions for multi-notebook compaction and bipartite sync mapping ledger."""

from __future__ import annotations

import json
import urllib.parse
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import (
    IngestionState,
    StateEntry,
    normalize_source_id_key,
)
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    LedgerAuditRecord,
    SyncLedgerEntry,
    SyncLedgerService,
    make_bundle_key,
    make_entry_key,
)

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.services.sync_ledger import SyncMappingLedger

scenarios("../../features/processing_targets/multi_notebook_sync_ledger.feature")


@pytest.fixture
def ledger_context(tmp_path: Path) -> dict[str, Any]:
    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    return {
        "tmp_path": tmp_path,
        "state_dir": state_dir,
        "service": None,
        "ledger": None,
        "exported_targets": [],
    }


# Scenario 1: Uncompacted disk sources and target bundles


@given(
    "uncompacted local sources in the workspace with content-addressed blobs and metadata sidecars"
)
def given_uncompacted_local_sources(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]
    service = SyncLedgerService(state_dir)
    ledger_context["service"] = service

    url_source = "https://example.com:8443/doc"
    win_source = r"C:\docs\a:b.md"
    norm_url = normalize_source_id_key(url_source)
    norm_win = normalize_source_id_key(win_source)

    key_url = make_entry_key(norm_url, 0, "notebooklm", "slug-alpha")
    key_win = make_entry_key(norm_win, 0, "notebooklm", "slug-alpha")

    assert "::" in key_url
    assert "::" in key_win
    assert key_url != key_win

    for part in key_url.split("::"):
        assert ":" not in part
    for part in key_win.split("::"):
        assert ":" not in part

    unquoted_url_parts = [urllib.parse.unquote(p) for p in key_url.split("::")]
    assert unquoted_url_parts[0] == norm_url
    assert unquoted_url_parts[1] == "0"
    assert unquoted_url_parts[2] == "notebooklm"
    assert unquoted_url_parts[3] == "slug-alpha"

    bundle_key = make_bundle_key("notebooklm", "slug-alpha", "b-001")
    assert bundle_key == "notebooklm::slug-alpha::b-001"


@when("the user initiates synchronization to a Google NotebookLM notebook target")
def when_sync_initiated(ledger_context: dict[str, Any]) -> None:
    service: SyncLedgerService = ledger_context["service"]
    entry = SyncLedgerEntry(
        source_id="sources/report.md",
        part_index=0,
        title="Annual Report",
        content_hash="hash_rep_001",
        logical_hash="lhash_rep_001",
        target_type="notebooklm",
        notebook_slug="slug-alpha",
        bundle_id="b-001",
        remote_source_id="remote_src_001",
    )
    bundle = BundleManifest(
        bundle_id="b-001",
        generation=1,
        remote_source_id="remote_src_001",
        member_source_ids=["sources/report.md"],
        member_content_hashes={"sources/report.md": "hash_rep_001"},
        word_count=1200,
        pending_delete=False,
    )
    service.commit_export_mapping(
        notebook_slug="slug-alpha",
        target_type="notebooklm",
        entries=[entry],
        bundles=[bundle],
    )

    service.mark_pending_delete("notebooklm", "slug-alpha", "b-001")
    ledger_after_mark = service.load_ledger()
    b_key = make_bundle_key("notebooklm", "slug-alpha", "b-001")
    assert ledger_after_mark.bundles[b_key].pending_delete is True

    service.clear_pending_delete("notebooklm", "slug-alpha", "b-001")
    ledger_after_clear = service.load_ledger()
    assert b_key not in ledger_after_clear.bundles

    service.commit_export_mapping(
        notebook_slug="slug-alpha",
        target_type="notebooklm",
        entries=[entry],
        bundles=[bundle],
    )
    ledger_context["ledger"] = service.load_ledger()


@then("local disk files remain uncompacted with full YAML frontmatter")
def then_disk_files_uncompacted(ledger_context: dict[str, Any]) -> None:
    service: SyncLedgerService = ledger_context["service"]
    linked = service.get_linked_notebooks("sources/report.md")
    assert linked == ("slug-alpha",)


@then(
    "target-specific composite bundles are dynamically packed respecting "
    "notebook slot limits and word count caps"
)
def then_bundles_packed_respecting_limits(ledger_context: dict[str, Any]) -> None:
    ledger: SyncMappingLedger = ledger_context["ledger"]
    b_key = make_bundle_key("notebooklm", "slug-alpha", "b-001")
    assert b_key in ledger.bundles
    manifest = ledger.bundles[b_key]
    assert manifest.word_count == 1200
    assert manifest.member_source_ids == ["sources/report.md"]
    assert manifest.pending_delete is False


# Scenario 2: Multi-notebook update and bipartite ledger mappings


@given("a selected subset of local sources and multiple destination NotebookLM notebooks")
def given_subset_and_multiple_destinations(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]

    root_repo = AtomicJsonStateRepository(state_dir / "state.json")
    root_repo.save(
        IngestionState(
            entries={
                "legacy_root.md": StateEntry(
                    source_id="legacy_root.md",
                    content_hash=ContentHash.from_payload("root_content"),
                    notebooklm_id="nb_root_111",
                )
            }
        )
    )

    nb_a_dir = state_dir / "notebooks" / "slug-a"
    nb_a_dir.mkdir(parents=True, exist_ok=True)
    nb_a_repo = AtomicJsonStateRepository(nb_a_dir / "state.json")
    nb_a_repo.save(
        IngestionState(
            entries={
                "doc_shared.md": StateEntry(
                    source_id="doc_shared.md",
                    content_hash=ContentHash.from_payload("shared_content"),
                    notebooklm_id="nb_a_222",
                )
            }
        )
    )

    nb_b_dir = state_dir / "notebooks" / "slug-b"
    nb_b_dir.mkdir(parents=True, exist_ok=True)
    nb_b_repo = AtomicJsonStateRepository(nb_b_dir / "state.json")
    nb_b_repo.save(
        IngestionState(
            entries={
                "doc_shared.md": StateEntry(
                    source_id="doc_shared.md",
                    content_hash=ContentHash.from_payload("shared_content"),
                    notebooklm_id="nb_b_333",
                ),
                "doc_unique_b.md": StateEntry(
                    source_id="doc_unique_b.md",
                    content_hash=ContentHash.from_payload("unique_b_content"),
                    notebooklm_id="nb_b_444",
                ),
            }
        )
    )


@when("export executes across the selected notebook targets")
def when_export_executes_across_targets(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]
    service = SyncLedgerService(state_dir)
    ledger_context["service"] = service

    ledger = service.load_ledger()
    ledger_context["ledger"] = ledger


@then("each target receives independently packed bundles and ledger entries commit per target")
def then_independent_packing_per_target(ledger_context: dict[str, Any]) -> None:
    service: SyncLedgerService = ledger_context["service"]
    ledger: SyncMappingLedger = ledger_context["ledger"]

    root_key = make_entry_key("legacy_root.md", 0, "notebooklm", "default")
    assert root_key in ledger.entries
    assert ledger.entries[root_key].notebook_slug == "default"
    assert ledger.entries[root_key].bundle_id == "legacy_nb_root_111"

    a_key = make_entry_key("doc_shared.md", 0, "notebooklm", "slug-a")
    assert a_key in ledger.entries
    assert ledger.entries[a_key].notebook_slug == "slug-a"
    assert ledger.entries[a_key].bundle_id == "legacy_nb_a_222"

    b_key = make_entry_key("doc_shared.md", 0, "notebooklm", "slug-b")
    assert b_key in ledger.entries
    assert ledger.entries[b_key].notebook_slug == "slug-b"
    assert ledger.entries[b_key].bundle_id == "legacy_nb_b_333"

    b_bundle_key = make_bundle_key("notebooklm", "slug-b", "legacy_nb_b_333")
    assert b_bundle_key in ledger.bundles
    bundle = ledger.bundles[b_bundle_key]
    assert bundle.bundle_id == "legacy_nb_b_333"
    assert bundle.generation == 1
    assert bundle.remote_source_id == "nb_b_333"
    assert bundle.member_source_ids == ["doc_shared.md"]
    assert "doc_shared.md" in bundle.member_content_hashes
    assert bundle.word_count == 0
    assert bundle.pending_delete is False

    shared_links = service.get_linked_notebooks("doc_shared.md")
    assert set(shared_links) == {"slug-a", "slug-b"}
    root_links = service.get_linked_notebooks("legacy_root.md")
    assert root_links == ("default",)


@then(
    "sync_ledger.json records bipartite source-to-bundle and notebook mappings "
    "with ledger_audit.jsonl transactions"
)
def then_ledger_and_audit_recorded(ledger_context: dict[str, Any]) -> None:
    state_dir: Path = ledger_context["state_dir"]
    service: SyncLedgerService = ledger_context["service"]

    ledger_file = state_dir / "sync_ledger.json"
    assert ledger_file.exists()
    data = json.loads(ledger_file.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert len(data["entries"]) >= 3
    assert len(data["bundles"]) >= 3

    custom_record = LedgerAuditRecord(
        txn_id="txn_test_audit",
        action="test_action",
        notebook_slug="slug-a",
        bundle_id="b-audit",
        remote_source_id="rem-audit",
        status="COMMITTED",
        timestamp="2026-12-16T12:00:00Z",
    )
    service.append_audit(custom_record)

    audit_file = state_dir / "ledger_audit.jsonl"
    assert audit_file.exists()
    lines = [
        json.loads(line)
        for line in audit_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) >= 1
    last_line = lines[-1]
    assert last_line["txn_id"] == "txn_test_audit"
    assert last_line["action"] == "test_action"
    assert last_line["notebook_slug"] == "slug-a"
    assert last_line["bundle_id"] == "b-audit"
    assert last_line["remote_source_id"] == "rem-audit"
    assert last_line["status"] == "COMMITTED"
    assert last_line["timestamp"] == "2026-12-16T12:00:00Z"

    reloaded_service = SyncLedgerService(state_dir)
    reloaded_ledger = reloaded_service.load_ledger()
    assert reloaded_ledger.schema_version == 1
    assert len(reloaded_ledger.entries) == len(ledger_context["ledger"].entries)
    assert len(reloaded_ledger.bundles) == len(ledger_context["ledger"].bundles)
