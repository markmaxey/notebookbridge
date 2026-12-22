"""BDD step definitions for UC-3 End-to-End Merge Notebooks Workflows.

Exercises real MergeNotebooksView, MultiNotebookConsolidationEngine,
ObsidianExporter, and NotebookBridgeUniversalApp with tmp_path disk,
cloud, and vault storage alongside a deterministic fake TargetProvider.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import (
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE = "../../features/e2e/uc_merge_notebooks_e2e.feature"


class FakeTargetProvider:
    """Deterministic in-memory TargetProvider satisfying the domain protocol."""

    def __init__(
        self,
        initial_notebooks: dict[str, list[dict[str, Any]]] | None = None,
    ) -> None:
        self.notebooks: dict[str, list[dict[str, Any]]] = (
            {k: list(v) for k, v in initial_notebooks.items()} if initial_notebooks else {}
        )
        self.id_map: dict[str, str] = {
            title: f"nb_{sanitize_notebook_slug(title)}" for title in self.notebooks
        }
        self.uploaded_docs: list[dict[str, Any]] = []

    def target_name(self) -> str:
        """Return backend identifier."""
        return "fake_provider"

    def ensure_notebook_exists(self, title: str) -> str:
        """Create or return destination notebook id."""
        if title not in self.notebooks:
            self.notebooks[title] = []
            self.id_map[title] = f"nb_{sanitize_notebook_slug(title)}"
        return self.id_map[title]

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        """Upload a source document and track call in memory."""
        doc_id = f"up_{document.id}"
        target_title: str | None = None
        for title, nid in self.id_map.items():
            if nid == notebook_id:
                target_title = title
                break
        if target_title is not None:
            self.notebooks[target_title].append(
                {
                    "id": doc_id,
                    "title": document.title,
                    "extractable": "true",
                    "content": document.content,
                }
            )
        self.uploaded_docs.append(
            {
                "notebook_id": notebook_id,
                "doc_id": doc_id,
                "document": document,
            }
        )
        return doc_id

    def list_notebooks(self) -> list[dict[str, str]]:
        """List current notebooks and source counts."""
        return [
            {
                "id": self.id_map[title],
                "title": title,
                "source_count": str(len(sources)),
            }
            for title, sources in self.notebooks.items()
        ]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        """List sources for the specified notebook."""
        for title, nid in self.id_map.items():
            if nid == notebook_id:
                return [
                    {
                        "id": str(s.get("id", "")),
                        "title": str(s.get("title", "")),
                        "kind": str(s.get("kind", "text")),
                        "extractable": str(s.get("extractable", "true")),
                        "content": str(s.get("content", "")),
                    }
                    for s in self.notebooks[title]
                ]
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        """Delete remote source from notebook."""
        for title, nid in self.id_map.items():
            if nid == notebook_id:
                self.notebooks[title] = [
                    s for s in self.notebooks[title] if str(s.get("id")) != remote_source_id
                ]
                return True
        return False

    def pull_sources(self, destination_id: str) -> list[SourceDocument]:
        """Pull extractable sources for the specified notebook."""
        return [
            SourceDocument(
                id=s["id"],
                title=s["title"],
                content=s["content"],
            )
            for s in self.list_sources(destination_id)
            if s.get("extractable") != "false" and s.get("content", "").strip()
        ]


@scenario(
    _FEATURE,
    "End-to-end Merge multiple existing source notebooks into a newly created destination notebook",
)
def test_merge_multiple_source_notebooks_to_new_destination() -> None:
    """Scenario 1: Merge multiple source notebooks into a newly created destination notebook."""


@scenario(
    _FEATURE,
    "End-to-end Merge notebooks into an existing destination notebook requiring explicit overwrite "
    "confirmation",
)
def test_merge_notebooks_into_existing_destination_with_overwrite() -> None:
    """Scenario 2: Merge into existing destination notebook with overwrite confirmation."""


@scenario(
    _FEATURE,
    "End-to-end Merge notebooks and export simultaneously to Obsidian Vault and Cloud Storage "
    "Backup",
)
def test_merge_notebooks_simultaneous_obsidian_and_cloud_export() -> None:
    """Scenario 3: Merge notebooks and export simultaneously to Obsidian and Cloud backup."""


@pytest.fixture
def merge_context(tmp_path: Path) -> dict[str, Any]:
    """Test scenario execution context holding paths, app, and runtime artifacts."""
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = tmp_path / "config.json"
    cfg_store = AppConfigStore(config_path=cfg_file)
    cfg_store.save(
        AppConfig(
            setup_completed=True,
            workspace_dir=str(ws_dir),
            obsidian_vault_dir=str(tmp_path / "vault"),
            cloud_backup_dir=str(tmp_path / "cloud_backup"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store, headless=True)

    return {
        "tmp_path": tmp_path,
        "ws_dir": ws_dir,
        "config_store": cfg_store,
        "app": app,
    }


# ---------------------------------------------------------------------------
# Scenario 1: Merge multiple source notebooks into newly created destination
# ---------------------------------------------------------------------------


@given("two or more existing source notebooks in the inventory")
def given_existing_source_notebooks(merge_context: dict[str, Any]) -> None:
    """Provision two source notebooks with extractable and unextractable sources."""
    initial_notebooks: dict[str, list[dict[str, Any]]] = {
        "Project Architecture": [
            {
                "id": "src_arch_1",
                "title": "System Topology",
                "kind": "text",
                "extractable": "true",
                "content": "Microservices and gateway topologies for the enterprise cluster.",
            },
            {
                "id": "src_arch_2",
                "title": "Whiteboard Diagram Recording",
                "kind": "audio",
                "extractable": "false",
                "content": "",
            },
        ],
        "Research Papers": [
            {
                "id": "src_res_1",
                "title": "Vector Embeddings Analysis",
                "kind": "text",
                "extractable": "true",
                "content": (
                    "Comparative performance of vector indexing models in high-dimensional space."
                ),
            },
        ],
    }

    provider = FakeTargetProvider(initial_notebooks)
    assert isinstance(provider, TargetProvider)

    app: NotebookBridgeUniversalApp = merge_context["app"]
    view = MergeNotebooksView(app)
    assert isinstance(view.consolidation_engine, MultiNotebookConsolidationEngine)

    view.attach_target_provider(provider)
    root_control = view.build()
    assert root_control is not None

    discovered = view.refresh_notebooks()
    assert len(discovered) >= 2

    merge_context["provider"] = provider
    merge_context["view"] = view
    merge_context["initial_notebooks"] = initial_notebooks


@when(
    "the user selects those source notebooks, reviews any unextractable-source warning, "
    "enters a new destination notebook name, and runs Merge"
)
def when_select_review_warning_and_run_merge(merge_context: dict[str, Any]) -> None:
    """Select source notebooks, inspect warning banner, set destination, and execute merge."""
    view: MergeNotebooksView = merge_context["view"]
    provider: FakeTargetProvider = merge_context["provider"]

    arch_id = provider.id_map["Project Architecture"]
    res_id = provider.id_map["Research Papers"]

    # Exercise guard branches (< 2 selections, empty destination name, toggle None)
    view.select_source_notebook(arch_id, selected=True)
    assert view.is_selection_valid is False
    assert view.run_merge() is None

    view.select_source_notebook(res_id, selected=True)
    assert view.is_selection_valid is True
    view.select_source_notebook(res_id, selected=None)
    assert view.is_selection_valid is False
    view.select_source_notebook(res_id, selected=None)
    assert view.is_selection_valid is True

    view._dest_name_field.value = ""  # noqa: SLF001
    view.destination_notebook_name = ""
    assert view.run_merge() is None

    warnings = view.refresh_unextractable_warnings()
    assert len(warnings) >= 1
    assert any("Whiteboard Diagram Recording" in w for w in warnings)
    assert view._unextractable_banner.visible is True  # noqa: SLF001

    dest_name = "Unified Research Vault"
    view.set_destination_name(dest_name)
    is_valid, _ = view.check_destination_collision()
    assert is_valid is True

    result = view.merge_selected_notebooks(dest_name, allow_overwrite=False)
    assert result is not None
    assert result.status == "success"

    merge_context["dest_name"] = dest_name
    merge_context["result"] = result


@then(
    "extractable sources are pulled onto disk, deduplicated, re-packed, "
    "and uploaded to the new destination notebook leaving originals intact"
)
def then_extractable_sources_merged_and_originals_intact(
    merge_context: dict[str, Any],
) -> None:
    """Verify on-disk bundles, target provider upload, and preservation of originals."""
    dest_name: str = merge_context["dest_name"]
    ws_dir: Path = merge_context["ws_dir"]
    provider: FakeTargetProvider = merge_context["provider"]
    result = merge_context["result"]

    # 1. Pulled onto disk in isolated destination folder
    dest_disk_dir = resolve_notebook_dir(ws_dir, dest_name)
    assert dest_disk_dir.exists()
    disk_files = list(dest_disk_dir.glob("*.md"))
    assert len(disk_files) > 0

    # 2. Re-packed and consolidated into bundles
    assert len(result.bundles) > 0
    all_content = " ".join(b.content for b in result.bundles)
    assert "Microservices and gateway topologies" in all_content
    assert "Comparative performance of vector indexing" in all_content

    # 3. Uploaded to newly created destination notebook
    dest_id = provider.id_map[dest_name]
    uploaded_for_dest = [u for u in provider.uploaded_docs if u["notebook_id"] == dest_id]
    assert len(uploaded_for_dest) > 0
    assert len(result.uploaded_doc_ids) == len(uploaded_for_dest)

    # 4. Originals left intact
    assert len(provider.notebooks["Project Architecture"]) == 2
    assert len(provider.notebooks["Research Papers"]) == 1
    assert "Whiteboard Diagram Recording" in result.skipped_unextractable


# ---------------------------------------------------------------------------
# Scenario 2: Merge into existing destination requiring overwrite confirmation
# ---------------------------------------------------------------------------


@given("two source notebooks and an existing destination notebook name")
def given_sources_and_existing_destination(merge_context: dict[str, Any]) -> None:
    """Provision two source notebooks and an existing destination notebook in inventory."""
    dest_name = "Existing Production Hub"
    initial_notebooks: dict[str, list[dict[str, Any]]] = {
        "Source Alpha": [
            {
                "id": "src_a_1",
                "title": "Alpha Protocol Spec",
                "kind": "text",
                "extractable": "true",
                "content": "Protocol definitions for Alpha telemetry nodes.",
            },
        ],
        "Source Beta": [
            {
                "id": "src_b_1",
                "title": "Beta Protocol Spec",
                "kind": "text",
                "extractable": "true",
                "content": "Protocol definitions for Beta telemetry nodes.",
            },
        ],
        dest_name: [
            {
                "id": "src_legacy_1",
                "title": "Legacy Production Notes",
                "kind": "text",
                "extractable": "true",
                "content": "Historical legacy notes.",
            },
        ],
    }

    provider = FakeTargetProvider(initial_notebooks)
    app: NotebookBridgeUniversalApp = merge_context["app"]
    view = MergeNotebooksView(app)

    view.attach_target_provider(provider)
    view.build()
    view.refresh_notebooks()

    alpha_id = provider.id_map["Source Alpha"]
    beta_id = provider.id_map["Source Beta"]

    view.select_source_notebook(alpha_id, selected=True)
    view.select_source_notebook(beta_id, selected=True)
    view.set_destination_name(dest_name)

    # Collision guard triggered initially because allow_overwrite is False
    is_valid, suggested = view.check_destination_collision()
    assert is_valid is False
    assert view.collision_warning is not None
    assert view._collision_banner.visible is True  # noqa: SLF001
    assert suggested != dest_name

    # Exercise refresh_notebooks & suggested name fallback before testing overwrite
    refreshed = view.refresh_notebooks()
    assert refreshed
    view.apply_suggested_destination_name()
    assert view.destination_notebook_name == suggested
    view.set_destination_name(dest_name)

    merge_context["provider"] = provider
    merge_context["view"] = view
    merge_context["dest_name"] = dest_name


@when("the user runs Merge and confirms the overwrite warning prompt")
def when_run_merge_with_overwrite_confirmation(merge_context: dict[str, Any]) -> None:
    """Confirm overwrite prompt and successfully execute merge."""
    view: MergeNotebooksView = merge_context["view"]

    # Blocked without overwrite confirmation
    blocked_result = view.run_merge()
    assert blocked_result is None
    assert "Destination collision" in view.status_message

    # Open Preview & Confirm and confirm JIT overwrite prompt
    preview_res = view.preview_merge()
    assert preview_res is not None
    assert view._jit_collision_container.visible is True  # noqa: SLF001

    view._jit_overwrite_confirm_checkbox.value = True  # noqa: SLF001
    view._on_jit_overwrite_changed()  # noqa: SLF001
    is_valid, _ = view.check_destination_collision()
    assert is_valid is True
    assert view._collision_banner.visible is False  # noqa: SLF001

    view._on_confirm_merge_clicked()  # noqa: SLF001
    result = view.last_result
    assert result is not None
    assert result.status == "success"

    merge_context["result"] = result


@then(
    "sources are extracted onto disk, deduplicated, and consolidated cleanly "
    "into the existing destination notebook"
)
def then_sources_consolidated_cleanly_into_existing_destination(
    merge_context: dict[str, Any],
) -> None:
    """Verify clean consolidation into existing destination on disk and provider."""
    dest_name: str = merge_context["dest_name"]
    ws_dir: Path = merge_context["ws_dir"]
    provider: FakeTargetProvider = merge_context["provider"]
    result = merge_context["result"]

    dest_disk_dir = resolve_notebook_dir(ws_dir, dest_name)
    assert dest_disk_dir.exists()
    assert len(list(dest_disk_dir.glob("*.md"))) > 0

    assert len(result.bundles) > 0
    assert result.target_notebook_name == dest_name

    dest_id = provider.id_map[dest_name]
    uploaded_for_dest = [u for u in provider.uploaded_docs if u["notebook_id"] == dest_id]
    assert len(uploaded_for_dest) > 0


# ---------------------------------------------------------------------------
# Scenario 3: Merge and export simultaneously to Obsidian and Cloud backup
# ---------------------------------------------------------------------------


@given("two source notebooks with overlapping documents")
def given_source_notebooks_with_overlapping_documents(
    merge_context: dict[str, Any],
) -> None:
    """Provision two notebooks sharing redundant documents and configure export paths."""
    shared_text = (
        "Shared architectural principles and microservice communication contracts "
        "defined for all cross-functional engineering teams across the organization."
    )

    initial_notebooks: dict[str, list[dict[str, Any]]] = {
        "Frontend Engineering": [
            {
                "id": "fe_doc_1",
                "title": "Architecture Principles",
                "kind": "text",
                "extractable": "true",
                "content": shared_text,
            },
            {
                "id": "fe_doc_2",
                "title": "UI Component Library",
                "kind": "text",
                "extractable": "true",
                "content": "Design tokens, accessibility guidelines, and atomic UI components.",
            },
        ],
        "Mobile Engineering": [
            {
                "id": "mob_doc_1",
                "title": "Architecture Principles (Duplicate)",
                "kind": "text",
                "extractable": "true",
                "content": shared_text,
            },
            {
                "id": "mob_doc_2",
                "title": "Mobile Offline Sync",
                "kind": "text",
                "extractable": "true",
                "content": "Local database replication and background synchronization loop.",
            },
        ],
    }

    vault_dir = merge_context["tmp_path"] / "obsidian_vault"
    cloud_backup_dir = merge_context["tmp_path"] / "cloud_backup"

    provider = FakeTargetProvider(initial_notebooks)
    app: NotebookBridgeUniversalApp = merge_context["app"]
    view = MergeNotebooksView(app)

    view.attach_target_provider(provider)
    view.obsidian_vault_dir = vault_dir
    view.cloud_backup_dir = cloud_backup_dir
    view.build()
    view.refresh_notebooks()

    fe_id = provider.id_map["Frontend Engineering"]
    mob_id = provider.id_map["Mobile Engineering"]

    view.select_source_notebook(fe_id, selected=True)
    view.select_source_notebook(mob_id, selected=True)

    merge_context["provider"] = provider
    merge_context["view"] = view
    merge_context["vault_dir"] = vault_dir
    merge_context["cloud_backup_dir"] = cloud_backup_dir


@when(
    "the user runs Merge and selects destination notebook plus Obsidian Vault "
    "and Cloud Storage Backup outputs"
)
def when_run_merge_with_all_export_targets(merge_context: dict[str, Any]) -> None:
    """Enable target backend, Obsidian vault, and Cloud backup exports, then run Merge."""
    view: MergeNotebooksView = merge_context["view"]
    dest_name = "Unified Multiplatform Guidelines"
    view._dest_name_field.value = dest_name  # noqa: SLF001
    view._on_dest_name_changed()  # noqa: SLF001

    view._on_checkbox_toggle(None, next(iter(view.selected_source_ids)))  # noqa: SLF001
    for nb_id in list(merge_context["provider"].id_map.values()):
        view.select_source_notebook(nb_id, selected=True)

    # Exercise programmatic export configuration (TD-036 delegated to NotebookSyncCoordinator)
    view.set_export_target(True)
    view.set_export_obsidian(True)
    view.set_export_cloud_backup(True)
    assert view.export_target_enabled is True
    assert view.export_obsidian_enabled is True
    assert view.export_cloud_backup_enabled is True

    view.preview_merge()
    assert view._preview_confirm_container.visible is True  # noqa: SLF001
    view._on_confirm_merge_clicked()  # noqa: SLF001
    result = view.last_result
    assert result is not None
    assert result.status == "success"

    merge_context["dest_name"] = dest_name
    merge_context["result"] = result


@then(
    "overlapping content is deduplicated on disk, written to the target notebook, "
    "formatted into the Obsidian vault, and mirrored to cloud backup"
)
def then_deduplicated_and_exported_to_all_targets(
    merge_context: dict[str, Any],
) -> None:
    """Verify deduplication stats, disk persistence, target upload, Obsidian, and backup."""
    dest_name: str = merge_context["dest_name"]
    ws_dir: Path = merge_context["ws_dir"]
    vault_dir: Path = merge_context["vault_dir"]
    cloud_backup_dir: Path = merge_context["cloud_backup_dir"]
    provider: FakeTargetProvider = merge_context["provider"]
    result = merge_context["result"]

    # 1. Overlapping content deduplicated on disk
    raw_count = int(result.deduplication_stats["raw_documents_count"])
    dedup_count = int(result.deduplication_stats["deduplicated_documents_count"])
    assert raw_count == 4
    assert dedup_count == 3  # Duplicate Architecture Principles pruned

    dest_disk_dir = resolve_notebook_dir(ws_dir, dest_name)
    assert dest_disk_dir.exists()
    disk_files = list(dest_disk_dir.glob("*.md"))
    assert len(disk_files) > 0

    # 2. Written to target notebook
    dest_id = provider.id_map[dest_name]
    uploaded_for_dest = [u for u in provider.uploaded_docs if u["notebook_id"] == dest_id]
    assert len(uploaded_for_dest) > 0

    # 3. Formatted into Obsidian vault using ObsidianExporter
    vault_slug = sanitize_notebook_slug(dest_name)
    vault_dest = vault_dir / vault_slug
    assert vault_dest.exists()
    vault_files = list(vault_dest.glob("*.md"))
    assert len(vault_files) > 0

    exporter = ObsidianExporter()
    assert isinstance(exporter, ObsidianExporter)

    for vf in vault_files:
        content = vf.read_text(encoding="utf-8")
        assert content.startswith("---")
        assert "title:" in content
        assert "# " in content

    # 4. Mirrored to cloud backup (timestamped directory: cloud_slug_YYYYMMDD_HHMMSS)
    cloud_slug = sanitize_notebook_slug(dest_name)
    cloud_matches = sorted(cloud_backup_dir.glob(f"{cloud_slug}_*"))
    assert len(cloud_matches) == 1
    cloud_dest = cloud_matches[0]
    assert re.fullmatch(rf"{re.escape(cloud_slug)}_\d{{8}}_\d{{6}}", cloud_dest.name)
    cloud_files = list(cloud_dest.glob("*.md"))
    assert len(cloud_files) > 0

    for cf in cloud_files:
        assert len(cf.read_text(encoding="utf-8")) > 0

    # 5. Exercise register_notebook_sources & session fallback resolution
    probe_view = MergeNotebooksView(merge_context["app"])
    probe_view.register_notebook_sources(
        "Custom Dict Notebook",
        [{"id": "c1", "title": "Custom 1", "content": "Custom content."}],
        unextractable=["Audio Item"],
    )
    probe_group = probe_view._resolve_single_title_group("Custom Dict Notebook", None)  # noqa: SLF001
    assert len(probe_group["documents"]) == 1
    assert probe_group["skipped_unextractable"] == ["Audio Item"]

    session_slug = "session_only_nb"
    session_obj = probe_view.state.switch_notebook("Session Only NB")
    session_obj.extracted_documents = [
        SourceDocument(id="s1", title="SessDoc", content="Session doc content.")
    ]
    session_obj.candidate_sources = [{"id": "u1", "title": "Unext", "extractable": "false"}]
    assert session_slug in probe_view.state.sessions
    sess_group = probe_view._resolve_single_title_group("Session Only NB", None)  # noqa: SLF001
    assert len(sess_group["documents"]) == 1
    assert sess_group["skipped_unextractable"] == ["Unext"]
