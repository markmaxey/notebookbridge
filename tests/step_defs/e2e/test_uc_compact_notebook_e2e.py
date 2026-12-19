"""Tier 1 E2E step definitions for UC-2: Compact a Notebook Workflows.

Binds all 4 scenarios from tests/features/e2e/uc_compact_notebook_e2e.feature.
Exercises REAL CompactNotebookView + SingleNotebookCompactionEngine + NotebookBridgeUniversalApp
with tmp_path backups/exports and deterministic fake TargetProvider.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ContentLossBlockedError
from notebookbridge.domain.models import ContextMetadata, SourceDocument, sanitize_notebook_slug
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    CompactionTargetMode,
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.pruning_service import SourcePruningEngine

FEATURE_FILE = "../../features/e2e/uc_compact_notebook_e2e.feature"


class FakeTargetProvider:
    """Deterministic fake TargetProvider tracking remote calls, uploads, and deletions."""

    def __init__(self, call_log: list[str] | None = None) -> None:
        self.call_log: list[str] = call_log if call_log is not None else []
        self.ensured_notebooks: list[str] = []
        self.notebook_ids: dict[str, str] = {}
        self.notebooks: dict[str, list[SourceDocument]] = {}
        self.raw_sources: dict[str, list[dict[str, Any]]] = {}
        self.uploaded_docs: list[tuple[str, SourceDocument]] = []
        self.deleted_sources: list[tuple[str, str]] = []

    def target_name(self) -> str:
        """Return backend identifier."""
        return "fake_notebooklm"

    def ensure_notebook_exists(self, title: str) -> str:
        """Ensure notebook exists and return deterministic remote ID."""
        self.call_log.append(f"ensure_notebook_exists:{title}")
        if title not in self.ensured_notebooks:
            self.ensured_notebooks.append(title)
        return self.notebook_ids.setdefault(title, f"remote_nb_{len(self.notebook_ids) + 1}")

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Record document upload and return remote document ID."""
        self.call_log.append(f"upload_document:{notebook_id}:{document.id}")
        self.uploaded_docs.append((notebook_id, document))
        return f"remote_doc_{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        """List all ensured notebooks."""
        self.call_log.append("list_notebooks")
        return [
            {"id": self.notebook_ids.get(name, name), "title": name}
            for name in self.ensured_notebooks
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, Any]]:
        """List sources for a notebook ID or notebook title."""
        self.call_log.append(f"list_sources:{notebook_id}")
        if notebook_id in self.raw_sources:
            return list(self.raw_sources[notebook_id])
        for title, nid in self.notebook_ids.items():
            if nid == notebook_id and title in self.raw_sources:
                return list(self.raw_sources[title])
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Record source deletion."""
        self.call_log.append(f"delete_source:{notebook_id}:{remote_source_id}")
        self.deleted_sources.append((notebook_id, remote_source_id))
        return True


@pytest.fixture
def context(tmp_path: Path) -> dict[str, Any]:
    """Build unified test context with universal app, view, and deterministic fake provider."""
    call_log: list[str] = []
    fake_target = FakeTargetProvider(call_log=call_log)
    compaction_engine = SingleNotebookCompactionEngine(call_log=call_log)

    config_store = AppConfigStore(config_path=tmp_path / "config.json")
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        config_store=config_store,
        target_gateway=None,
    )
    app.workspace_state.state_dir = tmp_path / "state"
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    setattr(app, "workspace_dir", tmp_path / "workspace")  # noqa: B010

    view = CompactNotebookView(
        app=app,
        compaction_engine=compaction_engine,
        target_provider=fake_target,
    )
    view.archive_dir_override = tmp_path / "archives"
    view.obsidian_vault_field.value = str(tmp_path / "obsidian_vault")

    return {
        "app": app,
        "view": view,
        "compaction_engine": compaction_engine,
        "target_provider": fake_target,
        "call_log": call_log,
        "tmp_path": tmp_path,
    }


# ============================================================================
# Scenario 1: Dry-Run Compaction
# ============================================================================


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Dry-Run Compaction extracts existing notebook to disk and previews "
        "savings without mutating targets"
    ),
)
def test_dry_run_compaction_previews_savings_without_mutation() -> None:
    """UC-2 Dry-Run Compaction extracts to disk and previews savings without target mutations."""


@given("an existing remote NotebookLM notebook with redundant or boilerplate-heavy sources")
def given_notebook_with_redundant_sources(context: dict[str, Any]) -> None:
    """Populate a remote notebook with layout noise and duplicate paragraphs."""
    notebook_name = "Cloud Architecture Research"
    context["notebook_name"] = notebook_name

    doc1 = SourceDocument(
        id="arch_doc_1",
        title="Microservices Overview",
        content=(
            "<nav>Main Site Navigation</nav>\n"
            "Cookie Policy: We collect session cookies for site performance.\n\n"
            "Microservices architecture decomposes applications into discrete services.\n\n"
            "Shared paragraph repeated identically across multiple organizational whitepapers.\n\n"
            "<footer>Copyright 2026 Enterprise Corp. All rights reserved.</footer>"
        ),
        metadata=ContextMetadata(
            resource_location="https://corp.example.com/arch1.html",
            scraped_at="2026-12-10T10:00:00+00:00",
            creation_date="2026-01-01",
            modification_date="2026-01-02",
            file_format="text/html",
        ),
    )
    doc2 = SourceDocument(
        id="arch_doc_2",
        title="Event Driven Pipelines",
        content=(
            "<header>Header Banner</header>\n"
            "Event-driven architecture decouples components through asynchronous messaging.\n\n"
            "Shared paragraph repeated identically across multiple organizational whitepapers.\n\n"
            "Cookie Policy: We collect session cookies for site performance.\n\n"
            "<footer>Copyright 2026 Enterprise Corp. All rights reserved.</footer>"
        ),
        metadata=ContextMetadata(
            resource_location="https://corp.example.com/arch2.html",
            scraped_at="2026-12-10T11:00:00+00:00",
            creation_date="2026-01-03",
            modification_date="2026-01-04",
            file_format="text/html",
        ),
    )
    doc3 = SourceDocument(
        id="arch_doc_3",
        title="Kubernetes Service Mesh",
        content=(
            "Service mesh technologies provide telemetry, security, and traffic routing.\n\n"
            "Shared paragraph repeated identically across multiple organizational whitepapers.\n\n"
            "Privacy policy and cookie notice agreement."
        ),
        metadata=ContextMetadata(
            resource_location="https://corp.example.com/arch3.html",
            scraped_at="2026-12-10T12:00:00+00:00",
            creation_date="2026-01-05",
            modification_date="2026-01-06",
            file_format="text/html",
        ),
    )

    docs = [doc1, doc2, doc3]
    context["documents"] = docs

    view: CompactNotebookView = context["view"]
    fake_target: FakeTargetProvider = context["target_provider"]

    fake_target.ensure_notebook_exists(notebook_name)
    fake_target.notebooks[notebook_name] = docs
    view.register_notebook(notebook_name, docs)


@when('the user selects the notebook in "Compact a Notebook" and runs Dry-Run Preview')
def when_select_notebook_and_run_dry_run(context: dict[str, Any], tmp_path: Path) -> None:
    """Select target notebook, extract sources to disk for analysis, and run preview."""
    view: CompactNotebookView = context["view"]
    notebook_name: str = context["notebook_name"]
    view.set_selected_notebook(notebook_name)

    exporter = LocalNotebookExporter(
        compaction_engine=view.compaction_engine,
        target_provider=view.target_provider,
    )
    extract_dir = tmp_path / "extracted_sources"
    extracted_files = exporter.extract_notebook_sources(
        notebook_name_or_id=notebook_name,
        output_dir=extract_dir,
    )
    context["extracted_files"] = extracted_files
    context["extract_dir"] = extract_dir

    result = view.preview_compaction()
    context["compaction_result"] = result


@then(
    "sources are extracted onto disk for analysis, projected word and bundle reductions display, "
    "and neither the remote notebook nor sync state is mutated"
)
def then_dry_run_analysis_and_no_mutation(context: dict[str, Any]) -> None:
    """Verify local extracted files, UI reductions, and target immutability."""
    extracted_files: list[Path] = context["extracted_files"]
    assert len(extracted_files) == len(context["documents"])
    for file_path in extracted_files:
        assert file_path.exists()
        assert file_path.stat().st_size > 0
        content = file_path.read_text(encoding="utf-8")
        assert "---" in content
        assert "resource_location" in content

    result: CompactionResult = context["compaction_result"]
    assert result.word_count_savings > 0
    assert result.bundle_count_reduction > 0

    view: CompactNotebookView = context["view"]
    assert view.metrics_container.visible is True
    assert str(result.word_count_savings) in view.metrics_summary_text.value
    assert str(result.bundle_count_reduction) in view.metrics_summary_text.value
    assert "None (dry-run preview)" in view.backup_path_text.value

    assert result.remote_synced is False
    assert result.state_updated is False

    fake_target: FakeTargetProvider = context["target_provider"]
    assert len(fake_target.uploaded_docs) == 0
    assert len(fake_target.deleted_sources) == 0

    # Verify BDD fix coverage for `CompactNotebookView`
    # 1. _resolve_archive_dir reads from config_store when app has no workspace_dir
    delattr(view.app, "workspace_dir")
    view.archive_dir_override = None
    config = view.app.config_store.load()
    config.workspace_dir = str(context["tmp_path"] / "config_workspace")
    view.app.config_store.save(config)

    resolved_arch = view._resolve_archive_dir()  # noqa: SLF001
    assert resolved_arch == Path(config.workspace_dir) / "archives"

    # 2. _export_to_cloud_backup uses cloud_backup_dir + sanitize_notebook_slug
    config.cloud_backup_dir = str(context["tmp_path"] / "cloud_backups_custom")
    view.app.config_store.save(config)

    result.target_notebook_name = "My Notebook #1! (Test)"
    cloud_dir = view._export_to_cloud_backup(result)  # noqa: SLF001
    assert cloud_dir.parent == Path(config.cloud_backup_dir)
    assert "my_notebook_" in cloud_dir.name


# ============================================================================
# Scenario 2: Replace In-Place with Confirmation and Backup
# ============================================================================


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Compact an existing notebook by replacing original resources in-place "
        "with user confirmation and local backup"
    ),
)
def test_compact_notebook_replace_in_place_with_backup() -> None:
    """UC-2 Compact notebook replacing in-place with user confirmation and local backup."""


@given(
    "an oversized existing NotebookLM notebook containing both extractable sources and "
    "unextractable items"
)
def given_oversized_notebook(context: dict[str, Any]) -> None:
    """Populate oversized notebook with extractable documents and unextractable items."""
    notebook_name = "Massive Multi-Source Repository"
    context["notebook_name"] = notebook_name

    extractable_docs: list[SourceDocument] = []
    for i in range(1, 6):
        doc = SourceDocument(
            id=f"doc_chapter_{i}",
            title=f"Technical Chapter {i}",
            content=(
                f"# Technical Chapter {i}\n\n"
                f"Detailed engineering breakdown for subsystem module {i}.\n\n"
                "Repeated global overview clause shared across every single subsystem chapter.\n\n"
                "Cookie Policy: Enterprise licensing terms apply.\n\n"
                "<footer>Global standard footer content.</footer>"
            ),
        )
        extractable_docs.append(doc)
    context["extractable_docs"] = extractable_docs

    unextractable_items = [
        "Executive Keynote Recording (Audio)",
        "Live System Demo (YouTube Stream)",
    ]
    context["unextractable_items"] = unextractable_items

    raw_sources_list: list[dict[str, Any]] = [
        {"id": doc.id, "title": doc.title, "content": doc.content, "extractable": "true"}
        for doc in extractable_docs
    ]
    raw_sources_list.extend(
        {"id": unext, "title": unext, "content": "", "extractable": "false"}
        for unext in unextractable_items
    )

    view: CompactNotebookView = context["view"]
    fake_target: FakeTargetProvider = context["target_provider"]

    fake_target.ensure_notebook_exists(notebook_name)
    fake_target.raw_sources[notebook_name] = raw_sources_list
    fake_target.notebooks[notebook_name] = extractable_docs

    view.register_notebook(
        notebook_name=notebook_name,
        sources=extractable_docs,
        unextractable=unextractable_items,
    )
    view.set_selected_notebook(notebook_name)


@when(
    "the user runs compaction, reviews the preview, and explicitly confirms "
    '"Replace Original Notebook Resources In-Place"'
)
def when_run_compaction_replace_inplace(context: dict[str, Any]) -> None:
    """Review preview, confirm in-place replacement, enable extra exports, and execute."""
    view: CompactNotebookView = context["view"]

    view._on_refresh_clicked()  # noqa: SLF001
    view.set_selected_notebook(context.get("notebook_name", view.get_selected_notebook_name()))

    view._on_compact_clicked()  # noqa: SLF001
    preview_result = view.last_compaction_result
    assert preview_result is not None
    assert preview_result.changes_needed is True
    assert preview_result.word_count_savings > 0
    assert view.preview_confirm_container.visible is True

    view.target_mode_radio.value = CompactionTargetMode.REPLACE_IN_PLACE.value
    view._on_target_mode_radio_changed()  # noqa: SLF001
    view.confirm_replace_checkbox.value = True
    view._on_confirm_replace_changed()  # noqa: SLF001

    view.keep_local_backup_checkbox.value = True
    view.export_obsidian_checkbox.value = True
    view._on_export_obsidian_changed()  # noqa: SLF001
    view.obsidian_vault_field.value = str(context["tmp_path"] / "obsidian_vault")
    view.cloud_storage_backup_checkbox.value = True

    view._on_confirm_compact_clicked()  # noqa: SLF001
    result = view.last_compaction_result
    assert result is not None
    context["compaction_result"] = result


@then(
    "a timestamped local backup is saved on disk, extractable sources are pruned and "
    "re-packed into fewer bundles replacing the original extractable items, unextractable "
    "items remain untouched, and optional disk/cloud exports succeed"
)
def then_replace_inplace_backup_and_exports(context: dict[str, Any]) -> None:
    """Verify local backup creation, bundle reduction, untouched unextractables, and exports."""
    result: CompactionResult = context["compaction_result"]
    fake_target: FakeTargetProvider = context["target_provider"]

    assert result.backup_path is not None
    assert result.backup_path.exists()
    backup_files = list(result.backup_path.glob("*.md"))
    assert len(backup_files) == len(context["extractable_docs"])

    assert result.compacted_bundle_count < result.original_source_count
    assert result.remote_synced is True
    assert len(fake_target.uploaded_docs) == result.compacted_bundle_count

    assert result.skipped_unextractable == context["unextractable_items"]
    for unext in context["unextractable_items"]:
        assert not any(unext in call for call in fake_target.call_log if "delete_source" in call)

    target_nb = result.target_notebook_name or result.notebook_name
    obsidian_root = Path(context["tmp_path"]) / "obsidian_vault"
    expected_vault_dir = obsidian_root / sanitize_notebook_slug(target_nb)
    assert expected_vault_dir.exists()
    obsidian_files = list(expected_vault_dir.glob("*.md"))
    assert len(obsidian_files) >= result.compacted_bundle_count
    assert not (expected_vault_dir / sanitize_notebook_slug(target_nb)).exists()

    exported_path = context["view"]._export_to_obsidian(result)  # noqa: SLF001
    assert exported_path == expected_vault_dir
    assert len(list(exported_path.glob("*.md"))) >= result.compacted_bundle_count

    cloud_dir = Path(context["tmp_path"]) / "downloads" / "cloud_backups"
    assert cloud_dir.exists()
    cloud_files = list(cloud_dir.rglob("*.md"))
    assert len(cloud_files) >= result.compacted_bundle_count


# ============================================================================
# Scenario 3: Create New Compacted Notebook with Warning
# ============================================================================


@scenario(
    FEATURE_FILE,
    (
        "End-to-end Compact an existing notebook into a brand-new NotebookLM notebook "
        "with unextractable-source warning"
    ),
)
def test_compact_notebook_create_new_with_warning() -> None:
    """UC-2 Compact notebook creating brand-new notebook with unextractable-source warning."""


@given("an existing NotebookLM notebook containing extractable sources and unextractable items")
def given_existing_notebook_with_unextractables(context: dict[str, Any]) -> None:
    """Set up existing notebook with extractable articles and unextractable media."""
    notebook_name = "Historical Archive Collection"
    context["notebook_name"] = notebook_name

    extractable_docs = [
        SourceDocument(
            id="hist_doc_1",
            title="Archival Record 1",
            content=(
                "# Archival Record 1\n\n"
                "Historical primary source documentation from expedition alpha.\n\n"
                "Universal archival catalog header and metadata block.\n\n"
                "<footer>Archival registry index footer.</footer>"
            ),
        ),
        SourceDocument(
            id="hist_doc_2",
            title="Archival Record 2",
            content=(
                "# Archival Record 2\n\n"
                "Historical primary source documentation from expedition beta.\n\n"
                "Universal archival catalog header and metadata block.\n\n"
                "<footer>Archival registry index footer.</footer>"
            ),
        ),
        SourceDocument(
            id="hist_doc_3",
            title="Archival Record 3",
            content=(
                "# Archival Record 3\n\n"
                "Historical primary source documentation from expedition gamma.\n\n"
                "Universal archival catalog header and metadata block."
            ),
        ),
    ]
    context["extractable_docs"] = extractable_docs

    unextractable_items = [
        "Expedition Oral History (Audio)",
        "Field Video Footage (YouTube)",
    ]
    context["unextractable_items"] = unextractable_items

    view: CompactNotebookView = context["view"]
    fake_target: FakeTargetProvider = context["target_provider"]

    fake_target.ensure_notebook_exists(notebook_name)
    fake_target.notebooks[notebook_name] = extractable_docs
    view.register_notebook(
        notebook_name=notebook_name,
        sources=extractable_docs,
        unextractable=unextractable_items,
    )
    view.set_selected_notebook(notebook_name)


@when(
    'the user chooses "Create New Compacted Notebook", reviews the warning listing unextractable '
    "items that remain only in the original notebook, and executes compaction"
)
def when_choose_create_new_and_execute(context: dict[str, Any]) -> None:
    """Select create new notebook mode, review unextractable warning, and execute compaction."""
    view: CompactNotebookView = context["view"]
    notebook_name: str = context["notebook_name"]
    new_nb_name = "Historical Archive Collection (Compacted 2026)"
    context["new_notebook_name"] = new_nb_name

    view.target_mode_radio.value = CompactionTargetMode.CREATE_NEW_NOTEBOOK.value
    view.target_mode = CompactionTargetMode.CREATE_NEW_NOTEBOOK
    view.new_notebook_name_field.value = new_nb_name
    view.confirm_replace_checkbox.value = False

    view._sync_unextractable_warning_banner(  # noqa: SLF001
        notebook_name, context["unextractable_items"]
    )
    assert view.unextractable_warning_container.visible is True
    warning_texts = [
        str(getattr(ctrl, "value", ""))
        for ctrl in view.unextractable_warning_column.controls
        if getattr(ctrl, "value", None)
    ]
    for unext in context["unextractable_items"]:
        assert any(unext in str(txt) for txt in warning_texts)

    result = view.execute_compaction()
    context["compaction_result"] = result

    # Also verify provider list_sources & candidate_sources fallback resolution paths
    list_only_provider = FakeTargetProvider()
    list_only_provider.raw_sources[notebook_name] = [
        {"id": doc.id, "title": doc.title, "content": doc.content, "extractable": "true"}
        for doc in context["extractable_docs"]
    ] + [
        {"id": f"unext_{idx}", "title": title, "content": "", "extractable": "false"}
        for idx, title in enumerate(context["unextractable_items"])
    ]
    probe_view = CompactNotebookView(app=context["app"], target_provider=list_only_provider)
    list_docs, list_unext = probe_view.resolve_notebook_sources(notebook_name)
    assert len(list_docs) == len(context["extractable_docs"])
    assert len(list_unext) == len(context["unextractable_items"])

    probe_view.target_provider = None
    probe_view.app.workspace_state.extracted_documents = []
    cand_file = context["tmp_path"] / "cand_note.txt"
    cand_file.write_text("Candidate document content for compaction fallback.", encoding="utf-8")
    probe_view.app.workspace_state.candidate_sources = [
        {"id": "cand_1", "title": "Cand 1", "path_or_url": str(cand_file), "selected": True}
    ]
    cand_docs, _ = probe_view.resolve_notebook_sources("Unregistered Candidate Notebook")
    assert len(cand_docs) == 1
    assert "Candidate document content" in cand_docs[0].content


@then(
    "pruned and re-packed bundles are written on disk and uploaded to the new NotebookLM notebook "
    "while leaving the original notebook completely untouched"
)
def then_bundles_uploaded_to_new_and_original_untouched(context: dict[str, Any]) -> None:
    """Verify uploads to new notebook and zero mutations to the original notebook."""
    result: CompactionResult = context["compaction_result"]
    fake_target: FakeTargetProvider = context["target_provider"]
    orig_nb_name: str = context["notebook_name"]
    new_nb_name: str = context["new_notebook_name"]

    assert result.backup_path is not None
    assert result.backup_path.exists()
    assert len(list(result.backup_path.glob("*.md"))) > 0

    assert result.target_notebook_name == new_nb_name
    assert new_nb_name in fake_target.ensured_notebooks
    assert result.remote_synced is True

    new_nb_id = fake_target.notebook_ids.get(new_nb_name)
    assert new_nb_id is not None
    assert all(nb_id == new_nb_id for nb_id, _ in fake_target.uploaded_docs)

    orig_nb_id = fake_target.notebook_ids.get(orig_nb_name)
    assert not any(nb_id == orig_nb_id for nb_id, _ in fake_target.uploaded_docs)
    assert not any(f"delete_source:{orig_nb_name}" in call for call in fake_target.call_log)
    assert not any(f"delete_source:{orig_nb_id}" in call for call in fake_target.call_log)


# ============================================================================
# Scenario 4: Content Loss Guardrail
# ============================================================================


@scenario(
    FEATURE_FILE,
    "End-to-end Content Loss Guardrail blocks destructive compaction unless explicitly confirmed",
)
def test_content_loss_guardrail_blocks_compaction() -> None:
    """UC-2 Content loss guardrail blocks destructive compaction unless explicitly confirmed."""


@given("pruning rules that would drop high-value unique entities from an extracted notebook")
def given_pruning_rules_with_unique_entities(context: dict[str, Any]) -> None:
    """Configure pruning engine with guardrail and documents containing unique entities."""
    pruning_engine = SourcePruningEngine(
        min_relevance_score=0.5,
        enable_guardrail=True,
    )
    view: CompactNotebookView = context["view"]
    view.pruning_engine = pruning_engine
    view.guardrail_enabled = True
    view.pruning_query = "Quantum Architecture Superposition"

    doc1 = SourceDocument(
        id="doc_retained",
        title="Quantum Architecture Report",
        content="Quantum computing qubits superposition technology overview.",
        url="https://tech.org/q1",
    )
    doc2 = SourceDocument(
        id="doc_candidate",
        title="Project QuantumX Specification",
        content=(
            "Project QuantumX uses proprietary entanglement protocol details for QuantumX engine."
        ),
        url="https://cooking.org/pasta",
    )
    docs = [doc1, doc2]
    notebook_name = "Critical Quantum Research"
    context["notebook_name"] = notebook_name
    context["documents"] = docs

    view.register_notebook(notebook_name, docs)
    view.set_selected_notebook(notebook_name)


@when("the user runs compaction without force-prune confirmation")
def when_run_compaction_without_force_prune(context: dict[str, Any]) -> None:
    """Attempt compaction without force prune confirmation and catch the guardrail error."""
    view: CompactNotebookView = context["view"]
    view.force_prune_checkbox.value = False
    view._on_force_prune_changed()  # noqa: SLF001

    # Exercise UI click handlers' ContentLossBlockedError recovery branches
    view._on_compact_clicked()  # noqa: SLF001
    assert view.guardrail_blocked is True
    view._on_confirm_compact_clicked()  # noqa: SLF001
    assert view.guardrail_blocked is True

    with pytest.raises(ContentLossBlockedError) as exc_info:
        view.execute_compaction(force_prune=False)

    context["caught_exception"] = exc_info.value


@then("the guardrail halts remote replacement or creation and explains the exact entities at risk")
def then_guardrail_halts_and_explains_entities(context: dict[str, Any]) -> None:
    """Verify guardrail halts remote modification and displays unique entities at risk."""
    view: CompactNotebookView = context["view"]
    fake_target: FakeTargetProvider = context["target_provider"]
    exc = context["caught_exception"]

    assert isinstance(exc, ContentLossBlockedError)
    assert view.guardrail_blocked is True
    assert view.content_loss_banner.visible is True

    assert len(fake_target.uploaded_docs) == 0
    assert len(fake_target.deleted_sources) == 0

    assert len(view.entities_at_risk) > 0
    assert any("QuantumX" in entity for entity in view.entities_at_risk)
    assert "Blocked:" in view.content_loss_text.value
    assert len(view.content_loss_column.controls) > 0
