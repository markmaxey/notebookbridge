"""Process & Targets workspace builder."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

import flet as ft

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.webhook_relay import (
    WebhookDispatchResult,
    WebhookRelayError,
    WebhookRelayHub,
)
from notebookbridge.domain.exceptions import (
    ContentLossBlockedError,
    InterfaceDriftError,
    ValidationError,
)
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument, TopicCluster
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.gui.pipeline import build_target_provider
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.workspaces._base import BaseWorkspace
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.notebook_consolidation import (
    MultiNotebookConsolidationEngine,
    MultiNotebookConsolidationResult,
    validate_merge_destination_name,
)
from notebookbridge.services.pruning_service import ContentLossGuardrail, SourcePruningEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.streaming_compactor import StreamingCompactor
from notebookbridge.services.target_engine import TargetProviderRegistry

if TYPE_CHECKING:
    from collections.abc import Sequence

    from notebookbridge.domain.models import ConsolidatedSource
    from notebookbridge.domain.target import TargetProvider

_MIN_MERGE_NOTEBOOKS = 2


@dataclass(frozen=True)
class _CleanPruneControls:
    boilerplate_chk: ft.Checkbox
    dedup_chk: ft.Checkbox
    domain_blacklist_field: ft.TextField
    min_words_field: ft.TextField
    max_boilerplate_field: ft.TextField
    noise_patterns_field: ft.TextField
    min_relevance_field: ft.TextField
    prune_query_field: ft.TextField
    force_prune_chk: ft.Checkbox
    similarity_field: ft.TextField
    mode_dropdown: ft.Dropdown
    max_words_field: ft.TextField
    target_capacity_field: ft.TextField
    streaming_chk: ft.Checkbox
    optimizer_chk: ft.Checkbox


@dataclass(frozen=True)
class _SyncControls:
    backend_dropdown: ft.Dropdown
    endpoint_field: ft.TextField
    api_key_field: ft.TextField
    obsidian_vault_field: ft.TextField


@dataclass(frozen=True)
class _SyncJob:
    bundles: list[ConsolidatedSource]
    docs: list[SourceDocument]
    consolidate_first: bool
    backend: str
    endpoint: str
    api_key: str
    vault_dir: Path
    gateway: Any
    state_dir: Path
    max_words: int
    mode: ConsolidationMode
    state_snapshot: IngestionState


class ProcessTargetsWorkspace(BaseWorkspace):
    """Workspace 3: Clean, Prune & Cluster, Compact & Merge, and Targets & Webhooks."""

    workspace_name = WorkspaceName.PROCESS_TARGETS

    def __init__(self, app: Any) -> None:  # noqa: ANN401
        super().__init__(app)
        self.compaction_engine: SingleNotebookCompactionEngine = SingleNotebookCompactionEngine()
        self.webhook_hub: WebhookRelayHub = WebhookRelayHub()
        self.topic_clusters: list[TopicCluster] = []
        self.last_compaction_result: CompactionResult | None = None
        self.last_merge_result: MultiNotebookConsolidationResult | None = None
        self.target_provider: TargetProvider | None = None
        self._notebook_groups: dict[str, list[SourceDocument]] = {}

        # Tab 1 persisted UI state
        self._enable_boilerplate_filter: bool = True
        self._enable_deduplication: bool = True
        self._domain_blacklist: str = ""
        self._min_word_count_str: str = ""
        self._max_boilerplate_ratio_str: str = ""
        self._noise_patterns_str: str = ""
        self._min_relevance_str: str = "0.0"
        self._prune_query: str = ""
        self._force_prune: bool = False
        self._similarity_threshold_str: str = "0.3"
        self._target_capacity_str: str = "50"
        self._use_streaming_compactor: bool = False
        self._use_bundle_optimizer: bool = False
        self._clean_prune_status: str = "Processing pipeline ready."
        self._cluster_summary: str = "No topic clusters computed yet."
        self._consolidation_summary: str = ""

        # Tab 2 persisted UI state
        self._compaction_notebook_title: str = "NotebookBridge Default"
        self._compaction_dry_run: bool = True
        self._compaction_status: str = "Compaction & merge preview ready."
        self._merge_source_notebooks: str = ""
        self._merge_dest_notebook: str = "Merged Notebook"
        self._merge_status: str = "Multi-notebook consolidation ready."

        # Live notebook inventory state
        self.live_notebooks: list[dict[str, str]] = []
        self.selected_notebook_id: str | None = None
        self.selected_merge_notebook_ids: set[str] = set()
        self._drift_fallback_active: bool = False
        self._drift_fallback_message: str = ""
        self._auth_fallback_active: bool = False
        self._auth_fallback_message: str = ""
        self._live_inventory_status: str = "Live notebook inventory ready."
        self._merge_allow_overwrite: bool = False
        self._live_inventory_column: ft.Column | None = None
        self._target_notebook_field: ft.TextField | None = None
        self._source_notebooks_field: ft.TextField | None = None

        # Tab 3 persisted UI state
        self._obsidian_vault_dir_override: Path | None = None
        self._target_status: str = ""
        self._webhook_url: str = ""
        self._webhook_secret: str = ""
        self._webhook_status: str = "No webhook endpoints registered."

    def attach_target_provider(self, provider: TargetProvider | None) -> None:
        """Attach an explicit TargetProvider instance for compaction and merge actions."""
        self.target_provider = provider

    def register_notebook_sources(
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument],
    ) -> None:
        """Register notebook documents for single-notebook compaction and multi-notebook merge."""
        docs = list(sources)
        self._notebook_groups[notebook_name] = docs
        self.compaction_engine.register_notebook(notebook_name, docs)

    def _page(self) -> ft.Page | None:
        page = getattr(self.app, "_page", None)
        return page if isinstance(page, ft.Page) else None

    def _effective_obsidian_vault_dir(self) -> Path:
        if self._obsidian_vault_dir_override is not None:
            return self._obsidian_vault_dir_override
        return self.state.downloads_dir / "obsidian_vault"

    def _has_raw_sources(self) -> bool:
        return bool(self.state.extracted_documents) or any(
            item.get("selected", True) and not item.get("is_mock")
            for item in self.state.candidate_sources
        )

    def _resolve_working_documents(self) -> list[SourceDocument]:
        if self.state.extracted_documents:
            return list(self.state.extracted_documents)

        docs: list[SourceDocument] = []
        seen_ids: set[str] = set()
        for item in self.state.candidate_sources:
            if not item.get("selected", True) or item.get("is_mock"):
                continue
            cid = str(item.get("id", "")).strip() or f"src_{len(docs) + 1}"
            if cid in seen_ids:
                continue
            title = str(item.get("title", cid))
            raw_path = str(item.get("path_or_url", "")).strip()
            content = str(item.get("content", "")).strip()
            is_local = False
            if not content and raw_path:
                candidate_path = Path(raw_path)
                if candidate_path.is_file():
                    content = candidate_path.read_text(encoding="utf-8", errors="ignore").strip()
                    is_local = True
            if not content:
                content = str(item.get("content_preview", "")).strip() or title

            docs.append(
                SourceDocument(
                    id=cid,
                    title=title,
                    content=content,
                    metadata=ContextMetadata(
                        source_url=raw_path,
                        title=title,
                        is_local=is_local or not raw_path.startswith(("http://", "https://")),
                    ),
                )
            )
            seen_ids.add(cid)
        return docs

    def _resolve_notebook_sources(self, notebook_name: str) -> list[SourceDocument]:
        if notebook_name in self._notebook_groups:
            return list(self._notebook_groups[notebook_name])
        registered = self.compaction_engine.get_notebook_sources(notebook_name)
        if registered:
            return registered

        provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if provider is not None:
            getter = getattr(provider, "get_notebook_sources", None)
            if callable(getter):
                docs = getter(notebook_name)
                if isinstance(docs, list):
                    return list(docs)
            notebooks_map = getattr(provider, "notebooks", None)
            if isinstance(notebooks_map, dict) and notebook_name in notebooks_map:
                return list(notebooks_map[notebook_name])

        return self._resolve_working_documents()

    def load_source_json_payload(  # noqa: C901, PLR0912
        self, payload_or_path: str | Path
    ) -> list[SourceDocument]:
        """Load and parse JSON payload or file path matching CLI schema into extracted_documents."""
        if isinstance(payload_or_path, Path):
            with payload_or_path.open(encoding="utf-8") as f:
                data = json.load(f)
        else:
            raw_str = str(payload_or_path).strip()
            candidate_path: Path | None = None
            if not raw_str.startswith(("{", "[")):
                try:
                    candidate = Path(raw_str).expanduser()
                    if candidate.is_file():
                        candidate_path = candidate
                except OSError:
                    candidate_path = None
            if candidate_path is not None:
                with candidate_path.open(encoding="utf-8") as f:
                    data = json.load(f)
            else:
                data = json.loads(raw_str)

        items: list[dict[str, Any]]
        if isinstance(data, list):
            items = [item for item in data if isinstance(item, dict)]
        elif isinstance(data, dict):
            if "sources" in data and isinstance(data["sources"], list):
                items = [item for item in data["sources"] if isinstance(item, dict)]
            else:
                items = [data]
        else:
            items = []

        new_docs: list[SourceDocument] = []
        for item in items:
            doc_id = str(item.get("id") or item.get("source_id") or "")
            title = str(item.get("title", ""))
            content = str(item.get("content", ""))
            url = str(
                item.get("url")
                or item.get("source_url")
                or (
                    item.get("metadata", {}).get("source_url")
                    if isinstance(item.get("metadata"), dict)
                    else ""
                )
                or ""
            )
            doc = SourceDocument(
                id=doc_id,
                title=title,
                content=content,
                url=url,
            )
            new_docs.append(doc)

        for doc in new_docs:
            if doc.id:
                for idx, existing in enumerate(self.state.extracted_documents):
                    if existing.id == doc.id:
                        self.state.extracted_documents[idx] = doc
                        break
                else:
                    self.state.extracted_documents.append(doc)
            else:
                self.state.extracted_documents.append(doc)

        return new_docs

    def build(self) -> ft.Control:
        """Build the Flet 1.1.4 control tree for Process & Targets."""
        return ft.Column(
            controls=[
                ft.Text(self.workspace_name.value, size=20, weight=ft.FontWeight.BOLD),
                self.build_tabs(
                    [
                        ("Clean, Prune & Cluster", self._build_clean_prune_tab()),
                        ("Compact & Merge", self._build_compact_merge_tab()),
                        ("Targets & Webhooks", self._build_targets_webhooks_tab()),
                    ]
                ),
            ],
            expand=True,
        )

    # --- Tab 1: Clean, Prune & Cluster ---

    def _build_clean_prune_tab(self) -> ft.Control:
        clean_prune_status = ft.Text(self._clean_prune_status, italic=True)
        cluster_summary_text = ft.Text(self._cluster_summary, italic=True)
        consolidation_summary_text = ft.Text(
            self._consolidation_summary
            or (
                f"Consolidation Mode: {self.state.consolidation_mode.value} | "
                f"Bundles: {len(self.state.consolidated_bundles)}"
            ),
            italic=True,
        )

        boilerplate_chk = ft.Checkbox(
            label="Enable Boilerplate Filter",
            value=self._enable_boilerplate_filter,
            on_change=lambda e: setattr(self, "_enable_boilerplate_filter", bool(e.control.value)),
        )
        dedup_chk = ft.Checkbox(
            label="Deduplicate Near-Duplicates & Paragraphs",
            value=self._enable_deduplication,
            on_change=lambda e: setattr(self, "_enable_deduplication", bool(e.control.value)),
        )
        domain_blacklist_field = ft.TextField(
            label="Domain Blacklist (comma-separated)",
            value=self._domain_blacklist,
            on_change=lambda e: setattr(self, "_domain_blacklist", e.control.value or ""),
        )
        min_words_field = ft.TextField(
            label="Min Word Count",
            value=self._min_word_count_str,
            on_change=lambda e: setattr(self, "_min_word_count_str", e.control.value or ""),
        )
        max_boilerplate_field = ft.TextField(
            label="Max Boilerplate Ratio (0.0-1.0)",
            value=self._max_boilerplate_ratio_str,
            on_change=lambda e: setattr(self, "_max_boilerplate_ratio_str", e.control.value or ""),
        )
        noise_patterns_field = ft.TextField(
            label="Noise Regex Patterns (comma-separated)",
            value=self._noise_patterns_str,
            on_change=lambda e: setattr(self, "_noise_patterns_str", e.control.value or ""),
        )
        min_relevance_field = ft.TextField(
            label="Min Relevance Score (0.0-1.0)",
            value=self._min_relevance_str,
            on_change=lambda e: setattr(self, "_min_relevance_str", e.control.value or ""),
        )
        prune_query_field = ft.TextField(
            label="Pruning Topic Query",
            value=self._prune_query,
            on_change=lambda e: setattr(self, "_prune_query", e.control.value or ""),
        )
        force_prune_chk = ft.Checkbox(
            label="Force Prune (override ContentLossGuardrail)",
            value=self._force_prune,
            on_change=lambda e: setattr(self, "_force_prune", bool(e.control.value)),
        )
        similarity_field = ft.TextField(
            label="Cluster Similarity Threshold",
            value=self._similarity_threshold_str,
            on_change=lambda e: setattr(self, "_similarity_threshold_str", e.control.value or ""),
        )
        mode_dropdown = ft.Dropdown(
            label="Consolidation Mode",
            value=self.state.consolidation_mode.value,
            options=[
                ft.dropdown.Option(ConsolidationMode.FULL_SYNC.value),
                ft.dropdown.Option(ConsolidationMode.CONSOLIDATE_ONLY.value),
                ft.dropdown.Option(ConsolidationMode.FILL_CAPACITY.value),
            ],
            on_select=lambda e: self._on_mode_change(
                getattr(e, "data", None) or e.control.value or "",
                consolidation_summary_text,
            ),
        )
        max_words_field = ft.TextField(
            label="Max Words Cap",
            value=str(self.state.max_words),
        )
        max_words_field.on_change = lambda e: self._on_max_words_change(
            max_words_field,
            e.control.value or "",
        )
        target_capacity_field = ft.TextField(
            label="Target Capacity (Sources)",
            value=self._target_capacity_str,
            on_change=lambda e: setattr(self, "_target_capacity_str", e.control.value or ""),
        )
        streaming_chk = ft.Checkbox(
            label="Use Streaming Compactor",
            value=self._use_streaming_compactor,
            on_change=lambda e: setattr(self, "_use_streaming_compactor", bool(e.control.value)),
        )
        optimizer_chk = ft.Checkbox(
            label="Use Bundle Optimizer",
            value=self._use_bundle_optimizer,
            on_change=lambda e: setattr(self, "_use_bundle_optimizer", bool(e.control.value)),
        )

        ctrls = _CleanPruneControls(
            boilerplate_chk=boilerplate_chk,
            dedup_chk=dedup_chk,
            domain_blacklist_field=domain_blacklist_field,
            min_words_field=min_words_field,
            max_boilerplate_field=max_boilerplate_field,
            noise_patterns_field=noise_patterns_field,
            min_relevance_field=min_relevance_field,
            prune_query_field=prune_query_field,
            force_prune_chk=force_prune_chk,
            similarity_field=similarity_field,
            mode_dropdown=mode_dropdown,
            max_words_field=max_words_field,
            target_capacity_field=target_capacity_field,
            streaming_chk=streaming_chk,
            optimizer_chk=optimizer_chk,
        )

        scrub_btn = ft.OutlinedButton(
            "Scrub & Deduplicate",
            icon=ft.Icons.CLEANING_SERVICES,
            on_click=lambda _e: self._on_scrub_and_deduplicate(ctrls, clean_prune_status),
        )
        prune_btn = ft.FilledButton(
            "Apply Pruning & Guardrail",
            icon=ft.Icons.CONTENT_CUT,
            on_click=lambda _e: self._on_apply_pruning(ctrls, clean_prune_status),
        )
        cluster_btn = ft.OutlinedButton(
            "Cluster Sources",
            icon=ft.Icons.HUB,
            on_click=lambda _e: self._on_cluster_sources(similarity_field, cluster_summary_text),
        )
        consolidate_btn = ft.FilledButton(
            "Consolidate Bundles",
            icon=ft.Icons.MERGE_TYPE,
            on_click=lambda _e: self._on_consolidate_bundles(ctrls, consolidation_summary_text),
        )

        source_json_field = ft.TextField(
            label="Source JSON Path or Payload",
            hint_text="Path to JSON file or raw JSON matching CLI --source-file",
            expand=True,
        )
        source_json_status = ft.Text("", italic=True)

        def _on_load_json(_e: Any) -> None:  # noqa: ANN401
            raw_val = (source_json_field.value or "").strip()
            if not raw_val:
                source_json_status.value = "Enter a file path or JSON payload."
                self.update_page()
                return
            try:
                loaded = self.load_source_json_payload(raw_val)
                source_json_status.value = f"Loaded {len(loaded)} document(s) from JSON."
            except Exception as exc:  # noqa: BLE001
                source_json_status.value = f"Failed to load JSON: {exc}"
            self.update_page()

        load_json_btn = ft.FilledButton(
            "Load Source JSON",
            icon=ft.Icons.UPLOAD_FILE,
            on_click=_on_load_json,
        )

        return ft.Column(
            controls=[
                ft.Text("CLI Source Payload Import", weight=ft.FontWeight.BOLD),
                ft.Row(controls=[source_json_field, load_json_btn], spacing=8),
                source_json_status,
                ft.Divider(),
                ft.Row(controls=[boilerplate_chk, dedup_chk], wrap=True),
                scrub_btn,
                ft.Divider(),
                domain_blacklist_field,
                ft.Row(
                    controls=[min_words_field, max_boilerplate_field, min_relevance_field],
                    wrap=True,
                ),
                noise_patterns_field,
                prune_query_field,
                force_prune_chk,
                prune_btn,
                clean_prune_status,
                ft.Divider(),
                similarity_field,
                cluster_btn,
                cluster_summary_text,
                ft.Divider(),
                ft.Row(controls=[mode_dropdown, max_words_field, target_capacity_field], wrap=True),
                ft.Row(controls=[streaming_chk, optimizer_chk], wrap=True),
                consolidate_btn,
                consolidation_summary_text,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=10,
            expand=True,
        )

    def _on_mode_change(self, mode_val: str, status_text: ft.Text) -> None:
        try:
            self.state.consolidation_mode = ConsolidationMode(mode_val)
            msg = (
                f"Consolidation Mode: {self.state.consolidation_mode.value} | "
                f"Bundles: {len(self.state.consolidated_bundles)}"
            )
            self._consolidation_summary = msg
            status_text.value = msg
            self.update_page()
        except ValueError as exc:
            self.record_error(exc, status_text)

    def _on_max_words_change(self, field: ft.TextField, raw_val: str) -> None:
        try:
            parsed = int(raw_val.strip())
        except ValueError:
            field.error = "Enter a positive integer (> 0)."
            self.update_page()
            return
        if parsed <= 0:
            field.error = "Enter a positive integer (> 0)."
            self.update_page()
            return
        field.error = None
        self.state.max_words = parsed
        overrides = getattr(self.app, "_config_overrides", None)
        if isinstance(overrides, dict):
            overrides["max_words"] = parsed
        self.update_page()

    def _on_scrub_and_deduplicate(
        self,
        ctrls: _CleanPruneControls,
        status_text: ft.Text,
    ) -> None:
        enable_bp = bool(ctrls.boilerplate_chk.value)
        enable_dedup = bool(ctrls.dedup_chk.value)
        self._enable_boilerplate_filter = enable_bp
        self._enable_deduplication = enable_dedup

        docs = self._resolve_working_documents()
        state_snapshot = IngestionState(entries=dict(self.state.ingestion_state.entries))

        def _task() -> tuple[list[SourceDocument], int, int]:
            working = list(docs)
            initial_count = len(working)
            if enable_bp:
                bf = BoilerplateFilter()
                cleaned_docs: list[SourceDocument] = []
                for doc in working:
                    if "<" in doc.content and ">" in doc.content:
                        cleaned_text = bf.clean_html(doc.content, doc.url or None)
                        cleaned_docs.append(replace(doc, content=cleaned_text, content_hash=None))
                    else:
                        cleaned_docs.append(doc)
                working = cleaned_docs

            state_dups = 0
            if enable_dedup:
                dedup_svc = DeduplicationService()
                non_state_docs: list[SourceDocument] = []
                for doc in working:
                    if dedup_svc.is_duplicate(doc, state_snapshot):
                        state_dups += 1
                    else:
                        non_state_docs.append(doc)
                redundancy = RedundancyPruningService()
                near_unique = redundancy.prune_near_duplicates(non_state_docs)
                working = redundancy.deduplicate_paragraphs_across_documents(near_unique)

            return working, initial_count, state_dups

        def _on_complete(res: tuple[list[SourceDocument], int, int]) -> None:
            working, initial_count, state_dups = res
            self.state.extracted_documents = working
            msg = (
                f"Scrub & deduplicate complete: {len(working)}/{initial_count} document(s) "
                f"retained ({state_dups} already synced duplicate(s) skipped)."
            )
            self._clean_prune_status = msg
            status_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._clean_prune_status = status_text.value or ""

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    @staticmethod
    def _parse_optional_int(field: ft.TextField, raw: str, *, minimum: int = 0) -> int | None:
        cleaned = raw.strip()
        if not cleaned:
            field.error = None
            return None
        try:
            val = int(cleaned)
        except ValueError as exc:
            field.error = f"Enter an integer >= {minimum}."
            raise ValidationError(field.error) from exc
        if val < minimum:
            field.error = f"Enter an integer >= {minimum}."
            raise ValidationError(field.error)
        field.error = None
        return val

    @staticmethod
    def _parse_optional_float(
        field: ft.TextField,
        raw: str,
        *,
        low: float = 0.0,
        high: float = 1.0,
    ) -> float | None:
        cleaned = raw.strip()
        if not cleaned:
            field.error = None
            return None
        try:
            val = float(cleaned)
        except ValueError as exc:
            field.error = f"Enter a number between {low} and {high}."
            raise ValidationError(field.error) from exc
        if val < low or val > high:
            field.error = f"Enter a number between {low} and {high}."
            raise ValidationError(field.error)
        field.error = None
        return val

    def _on_apply_pruning(
        self,
        ctrls: _CleanPruneControls,
        status_text: ft.Text,
    ) -> None:
        min_words_raw = ctrls.min_words_field.value or ""
        max_bp_raw = ctrls.max_boilerplate_field.value or ""
        min_rel_raw = ctrls.min_relevance_field.value or ""
        blacklist_raw = ctrls.domain_blacklist_field.value or ""
        patterns_raw = ctrls.noise_patterns_field.value or ""
        query_raw = ctrls.prune_query_field.value or ""
        force_prune = bool(ctrls.force_prune_chk.value)

        self._min_word_count_str = min_words_raw
        self._max_boilerplate_ratio_str = max_bp_raw
        self._min_relevance_str = min_rel_raw
        self._domain_blacklist = blacklist_raw
        self._noise_patterns_str = patterns_raw
        self._prune_query = query_raw
        self._force_prune = force_prune

        try:
            min_words = self._parse_optional_int(ctrls.min_words_field, min_words_raw)
            max_bp = self._parse_optional_float(ctrls.max_boilerplate_field, max_bp_raw)
            min_rel = self._parse_optional_float(ctrls.min_relevance_field, min_rel_raw)
        except ValidationError as exc:
            self.record_error(exc, status_text)
            self._clean_prune_status = status_text.value or ""
            return

        blacklist = [d.strip() for d in blacklist_raw.split(",") if d.strip()]
        patterns = [p.strip() for p in patterns_raw.split(",") if p.strip()]
        docs = self._resolve_working_documents()
        query = query_raw.strip()

        def _task() -> tuple[list[SourceDocument], int, float, int]:
            engine = SourcePruningEngine(
                domain_blacklist=blacklist or None,
                min_word_count=min_words,
                max_boilerplate_ratio=max_bp,
                noise_patterns=patterns or None,
                min_relevance_score=min_rel if min_rel is not None else 0.0,
                enable_guardrail=True,
                guardrail=ContentLossGuardrail(),
            )
            retained, report = engine.prune_with_guardrail(
                docs,
                query=query,
                force_prune=force_prune,
            )
            return (
                retained,
                len(docs) - len(retained),
                report.overall_retention_score,
                report.bypassed_count,
            )

        def _on_complete(res: tuple[list[SourceDocument], int, float, int]) -> None:
            retained, pruned_count, score, bypassed = res
            self.state.extracted_documents = retained
            msg = (
                f"Pruning complete: {len(retained)} retained, {pruned_count} pruned "
                f"(retention={score:.0%}, bypassed={bypassed})."
            )
            self._clean_prune_status = msg
            status_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._clean_prune_status = status_text.value or ""

        try:
            self.coordinator.run_background_task(
                _task,
                page=self._page(),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except ContentLossBlockedError as exc:
            _on_error(exc)
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_cluster_sources(
        self,
        similarity_field: ft.TextField,
        cluster_summary_text: ft.Text,
    ) -> None:
        raw_threshold = similarity_field.value or ""
        self._similarity_threshold_str = raw_threshold
        try:
            threshold = self._parse_optional_float(similarity_field, raw_threshold)
        except ValidationError as exc:
            self.record_error(exc, cluster_summary_text)
            self._cluster_summary = cluster_summary_text.value or ""
            return

        resolved_threshold = 0.3 if threshold is None else threshold
        docs = self._resolve_working_documents()

        def _task() -> list[TopicCluster]:
            engine = SemanticClusteringEngine(similarity_threshold=resolved_threshold)
            return engine.cluster_documents(docs)

        def _on_complete(clusters: list[TopicCluster]) -> None:
            self.topic_clusters = clusters
            if not clusters:
                msg = "No topic clusters formed (0 documents)."
            else:
                parts = [
                    f"{c.cluster_id} '{c.title}' [{', '.join(c.source_ids)}]" for c in clusters
                ]
                msg = f"Topic Clusters ({len(clusters)}): " + "; ".join(parts)
            self._cluster_summary = msg
            cluster_summary_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, cluster_summary_text)
            self._cluster_summary = cluster_summary_text.value or ""

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_consolidate_bundles(
        self,
        ctrls: _CleanPruneControls,
        summary_text: ft.Text,
    ) -> None:
        max_words_raw = str(ctrls.max_words_field.value or "")
        target_cap_raw = str(ctrls.target_capacity_field.value or "")
        self._target_capacity_str = target_cap_raw
        use_stream = bool(ctrls.streaming_chk.value)
        use_optimizer = bool(ctrls.optimizer_chk.value)
        self._use_streaming_compactor = use_stream
        self._use_bundle_optimizer = use_optimizer

        mode_str = str(ctrls.mode_dropdown.value or self.state.consolidation_mode.value)
        try:
            mode = ConsolidationMode(mode_str)
            max_words = self._parse_optional_int(
                ctrls.max_words_field, max_words_raw or str(self.state.max_words), minimum=1
            )
            target_capacity = self._parse_optional_int(
                ctrls.target_capacity_field, target_cap_raw, minimum=1
            )
        except (ValidationError, ValueError) as exc:
            self.record_error(exc, summary_text)
            self._consolidation_summary = summary_text.value or ""
            return

        resolved_max_words = max_words or self.state.max_words
        resolved_capacity = target_capacity or 50
        self.state.max_words = resolved_max_words
        self.state.consolidation_mode = mode
        docs = self._resolve_working_documents()
        nb_name = self._compaction_notebook_title or "default"

        def _task() -> tuple[list[ConsolidatedSource], str]:
            working = list(docs)
            stream_note = ""
            if use_stream and working:
                working, s_report = StreamingCompactor().process_stream(working)
                stream_note = (
                    f" | streaming: {s_report.original_size_bytes}B->"
                    f"{s_report.compacted_size_bytes}B"
                )

            service = ConsolidationService(default_max_words=resolved_max_words)
            if use_optimizer:
                filtered = service._filter_documents_by_mode(  # noqa: SLF001
                    working, mode, resolved_capacity
                )
                bundles = BundleOptimizer().create_optimal_bundles(
                    filtered, max_words_per_bundle=resolved_max_words
                )
            else:
                bundles = service.consolidate(
                    working,
                    notebook_name=nb_name,
                    max_words=resolved_max_words,
                    mode=mode,
                    target_capacity=resolved_capacity,
                )
            return bundles, stream_note

        def _on_complete(res: tuple[list[ConsolidatedSource], str]) -> None:
            bundles, stream_note = res
            self.state.consolidated_bundles = bundles
            total_words = sum(b.word_count for b in bundles)
            msg = (
                f"Consolidated {len(bundles)} bundle(s), total_words={total_words} "
                f"(mode={mode.value}, max_words={resolved_max_words}{stream_note})."
            )
            self._consolidation_summary = msg
            summary_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, summary_text)
            self._consolidation_summary = summary_text.value or ""

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    # --- Tab 2: Compact & Merge ---

    @property
    def live_inventory_status(self) -> str:
        """Current status message for live notebook inventory."""
        return self._live_inventory_status

    @property
    def drift_fallback_active(self) -> bool:
        """Whether manual fallback banner is active due to interface drift."""
        return self._drift_fallback_active

    @property
    def drift_fallback_message(self) -> str:
        """Manual fallback message when interface drift occurs."""
        return self._drift_fallback_message

    @property
    def auth_fallback_active(self) -> bool:
        """Whether manual fallback banner is active due to unauthenticated session."""
        return self._auth_fallback_active

    @property
    def auth_fallback_message(self) -> str:
        """Manual fallback message when authentication is required."""
        return self._auth_fallback_message

    @property
    def compaction_status(self) -> str:
        """Current status message for compaction & merge actions."""
        return self._compaction_status

    @property
    def compaction_notebook_title(self) -> str:
        """Active target notebook title for compaction."""
        return self._compaction_notebook_title

    @property
    def merge_status(self) -> str:
        """Current status message for multi-notebook merge."""
        return self._merge_status

    @property
    def merge_allow_overwrite(self) -> bool:
        """Whether overwrite of existing notebook is allowed during merge."""
        return self._merge_allow_overwrite

    def _sync_app_reauth_banner(self) -> None:
        sync_fn = getattr(self.app, "_sync_reauth_banner", None)
        if callable(sync_fn):
            sync_fn()

    def refresh_live_notebooks(  # noqa: C901, PLR0912, PLR0915
        self,
        status_text: ft.Text | None = None,
        *,
        update_ui: bool = True,
    ) -> list[dict[str, str]]:
        """Fetch remote notebooks from active TargetProvider, handling drift and auth cleanly."""
        self._drift_fallback_active = False
        self._drift_fallback_message = ""
        self._auth_fallback_active = False
        self._auth_fallback_message = ""

        try:
            provider = self.target_provider or self._resolve_provider_for_compaction(dry_run=False)
            if provider is None:
                msg = "No target provider available to refresh notebooks."
                self._live_inventory_status = msg
                if update_ui:
                    if status_text is not None:
                        status_text.value = msg
                    self.update_page()
                return []
            notebooks = provider.list_notebooks()
        except ValidationError as exc:
            self._auth_fallback_active = True
            self.state.auth_required = True
            msg = f"Authentication required: {exc}. Use manual notebook entry or 1-click re-auth."
            self._auth_fallback_message = msg
            self._live_inventory_status = msg
            if update_ui:
                self._sync_app_reauth_banner()
                if status_text is not None:
                    status_text.value = msg
                self._render_inventory_controls()
                self.update_page()
            return []
        except InterfaceDriftError:
            self._drift_fallback_active = True
            msg = "Interface drift detected. Use manual notebook entry."
            self._drift_fallback_message = msg
            self._live_inventory_status = msg
            if update_ui:
                if status_text is not None:
                    status_text.value = msg
                self._render_inventory_controls()
                self.update_page()
            return []
        except Exception as exc:  # noqa: BLE001
            if update_ui:
                self.record_error(exc, status_text)
                self._live_inventory_status = (status_text.value if status_text else str(exc)) or ""
                self._render_inventory_controls()
                self.update_page()
            else:
                self._live_inventory_status = str(exc)
            return []

        self.live_notebooks = list(notebooks)
        self.state.live_notebooks = list(notebooks)
        if not self._auth_fallback_active:
            self.state.auth_required = False
        msg = f"Loaded {len(notebooks)} live notebook(s)."
        self._live_inventory_status = msg
        if update_ui:
            self._sync_app_reauth_banner()
            if status_text is not None:
                status_text.value = msg
            self._render_inventory_controls()
            self.update_page()
        return self.live_notebooks

    def trigger_reauth(self, status_text: ft.Text | None = None) -> None:
        """Trigger 1-click re-auth on active gateway or app coordinator."""
        gateway = getattr(self.app, "_target_gateway", None)
        provider = self.target_provider
        if gateway is None and provider is not None:
            gateway = getattr(provider, "gateway", None)

        def _auth_task() -> bool:
            if gateway is not None and hasattr(gateway, "authenticate"):
                timeout_ms = max(1, getattr(self.state, "auth_timeout_seconds", 300)) * 1000
                try:
                    return bool(gateway.authenticate(timeout_ms=timeout_ms))
                except TypeError:
                    return bool(gateway.authenticate())
            return False

        def _on_auth_done(ok: bool) -> None:  # noqa: FBT001
            if ok:
                msg = "Authentication succeeded. Refreshing notebooks..."
                self._auth_fallback_active = False
                self._auth_fallback_message = ""
                self.state.auth_required = False
                self._sync_app_reauth_banner()
                self._live_inventory_status = msg
                if status_text is not None:
                    status_text.value = msg
                self.refresh_live_notebooks(status_text)
            else:
                msg = "Authentication did not succeed. Use manual notebook entry."
                self._live_inventory_status = msg
                if status_text is not None:
                    status_text.value = msg
                self.update_page()

        self.coordinator.run_background_task(
            _auth_task,
            page=self._page(),
            on_complete=_on_auth_done,
            on_error=lambda exc: self.record_error(exc, status_text),
        )

    def _on_refresh_notebooks_clicked(self, status_text: ft.Text) -> None:
        """Handle Refresh Notebooks click via background task."""

        def _task() -> list[dict[str, str]]:
            return self.refresh_live_notebooks(status_text=None, update_ui=False)

        def _on_complete(_notebooks: list[dict[str, str]]) -> None:
            self._sync_app_reauth_banner()
            status_text.value = self._live_inventory_status
            self._render_inventory_controls()
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._live_inventory_status = status_text.value or ""
            self._sync_app_reauth_banner()
            self._render_inventory_controls()
            self.update_page()

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def select_live_notebook(self, notebook_id: str) -> None:
        """Select a notebook from live inventory as target for compaction/updates."""
        self.selected_notebook_id = notebook_id
        for nb in self.live_notebooks:
            if nb.get("id") == notebook_id:
                title = nb.get("title", "")
                self._compaction_notebook_title = title
                if self._target_notebook_field is not None:
                    self._target_notebook_field.value = title
                if hasattr(self.app, "set_active_notebook") and callable(
                    self.app.set_active_notebook
                ):
                    self.app.set_active_notebook(title)
                else:
                    self.state.active_notebook = title
                break
        self._render_inventory_controls()
        self.update_page()

    def select_merge_notebook(self, notebook_id: str) -> None:
        """Toggle notebook selection in multi-notebook merge list."""
        if notebook_id in self.selected_merge_notebook_ids:
            self.selected_merge_notebook_ids.remove(notebook_id)
        else:
            self.selected_merge_notebook_ids.add(notebook_id)

        selected_titles = [
            nb.get("title", "")
            for nb in self.live_notebooks
            if nb.get("id") in self.selected_merge_notebook_ids
        ]
        self._merge_source_notebooks = ", ".join(selected_titles)
        if self._source_notebooks_field is not None:
            self._source_notebooks_field.value = self._merge_source_notebooks
        self._render_inventory_controls()
        self.update_page()

    def _render_inventory_controls(self) -> None:
        """Render controls inside the live inventory column."""
        if self._live_inventory_column is None:
            return

        items: list[ft.Control] = []
        if self._auth_fallback_active:
            items.append(
                ft.Container(
                    content=ft.Row(
                        controls=[
                            ft.Text(self._auth_fallback_message, color=ft.Colors.RED_900),
                            ft.FilledButton(
                                "1-Click Re-Auth",
                                icon=ft.Icons.LOCK_OPEN,
                                on_click=lambda _e: self.trigger_reauth(),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    bgcolor=ft.Colors.RED_50,
                    padding=8,
                    border_radius=4,
                )
            )
        elif self._drift_fallback_active:
            items.append(
                ft.Container(
                    content=ft.Text(self._drift_fallback_message, color=ft.Colors.AMBER_900),
                    bgcolor=ft.Colors.AMBER_50,
                    padding=8,
                    border_radius=4,
                )
            )

        for nb in self.live_notebooks:
            nb_id = nb.get("id", "")
            nb_title = nb.get("title", "")
            source_count = nb.get("source_count", "0")
            is_targeted = nb_id == self.selected_notebook_id
            is_merged = nb_id in self.selected_merge_notebook_ids

            items.append(
                ft.Row(
                    controls=[
                        ft.Text(
                            f"{nb_title} ({source_count} sources)",
                            weight=ft.FontWeight.BOLD if is_targeted else ft.FontWeight.NORMAL,
                        ),
                        ft.OutlinedButton(
                            "Target",
                            icon=ft.Icons.CHECK_CIRCLE
                            if is_targeted
                            else ft.Icons.RADIO_BUTTON_UNCHECKED,
                            on_click=lambda _e, nid=nb_id: self.select_live_notebook(nid),
                        ),
                        ft.Checkbox(
                            label="Merge",
                            value=is_merged,
                            on_change=lambda _e, nid=nb_id: self.select_merge_notebook(nid),
                        ),
                    ],
                    spacing=8,
                )
            )

        self._live_inventory_column.controls = items

    def sync_or_compact_selected_notebook(
        self,
        new_sources: Sequence[SourceDocument] = (),
        removed_source_ids: Sequence[str] = (),
        *,
        dry_run: bool = False,
        status_text: ft.Text | None = None,
        update_ui: bool = True,
    ) -> CompactionResult:
        """Execute single-notebook compaction on currently selected notebook with live metrics."""
        nb_id = self.selected_notebook_id or ""
        nb_title = self._compaction_notebook_title or "NotebookBridge Default"
        provider = self.target_provider or self._resolve_provider_for_compaction(dry_run=dry_run)
        backups_dir = self.state.downloads_dir / "backups"
        max_words = self.state.max_words

        state_repo = None
        if not dry_run:
            state_file = self.state.state_dir / "state.json"
            if self.compaction_engine.state_repository is None:
                state_repo = AtomicJsonStateRepository(state_file)
                self.compaction_engine.state_repository = state_repo
            else:
                state_repo = self.compaction_engine.state_repository

        if provider is not None and nb_id and hasattr(provider, "list_sources"):
            result = self.compaction_engine.compact_live_notebook(
                notebook_id=nb_id,
                notebook_name=nb_title,
                target_provider=provider,
                new_sources=new_sources,
                max_words=max_words,
                archive_dir=backups_dir,
                dry_run=dry_run,
                removed_source_ids=removed_source_ids,
            )
        else:
            result = self.compaction_engine.apply_source_mutations(
                notebook_name=nb_title,
                added_or_updated=new_sources,
                removed_source_ids=removed_source_ids,
                target_provider=provider,
                archive_dir=backups_dir,
                max_words=max_words,
                dry_run=dry_run,
                force_compaction=True,
            )

        if not dry_run and state_repo is not None and getattr(result, "state_updated", False):
            self.state.ingestion_state = state_repo.load()

        self.last_compaction_result = result
        summary = result.format_metrics_summary()
        self._compaction_status = summary
        if update_ui:
            if status_text is not None:
                status_text.value = summary
            self.update_page()
        return result

    def _collect_merge_source_groups(
        self,
        provider: TargetProvider | None,
        selected_titles: Sequence[str],
    ) -> list[dict[str, Any]]:
        source_groups: list[dict[str, Any]] = []
        if provider is not None and hasattr(provider, "list_sources"):
            for nb in self.live_notebooks:
                if (
                    nb.get("id") in self.selected_merge_notebook_ids
                    or nb.get("title") in selected_titles
                ):
                    raw_sources = provider.list_sources(nb["id"])
                    docs = [
                        SourceDocument(
                            id=str(s.get("id", "")),
                            title=str(s.get("title") or s.get("id", "")),
                            content=str(s.get("content", "")),
                        )
                        for s in raw_sources
                        if str(s.get("extractable", "true")).strip().lower() != "false"
                        and str(s.get("content", "")).strip()
                    ]
                    source_groups.append({"name": nb.get("title", ""), "documents": docs})
        if not source_groups:
            source_groups = [
                {"name": name, "documents": self._resolve_notebook_sources(name)}
                for name in selected_titles
            ]
        return source_groups

    def merge_selected_notebooks(
        self,
        dest_notebook_title: str | None = None,
        *,
        allow_overwrite: bool = False,
        dry_run: bool = False,
        status_text: ft.Text | None = None,
        update_ui: bool = True,
    ) -> MultiNotebookConsolidationResult | None:
        """Merge selected notebooks into destination notebook, guarding against collisions."""
        dest_title = (dest_notebook_title or self._merge_dest_notebook).strip() or "Merged Notebook"
        self._merge_dest_notebook = dest_title

        selected_titles = [
            nb.get("title", "")
            for nb in self.live_notebooks
            if nb.get("id") in self.selected_merge_notebook_ids
        ]
        if not selected_titles and self._merge_source_notebooks:
            selected_titles = [
                s.strip() for s in self._merge_source_notebooks.split(",") if s.strip()
            ]

        existing_titles = [nb.get("title", "") for nb in self.live_notebooks]
        for name in self._notebook_groups:
            if name not in existing_titles:
                existing_titles.append(name)

        is_valid, suggested = validate_merge_destination_name(
            dest_title, selected_titles, existing_titles, allow_overwrite=allow_overwrite
        )
        if not is_valid:
            msg = f"Destination collision: '{dest_title}' exists. Suggested: '{suggested}'"
            self._merge_status = msg
            if update_ui:
                if status_text is not None:
                    status_text.value = msg
                self.update_page()
            return None

        provider = self.target_provider or self._resolve_provider_for_compaction(dry_run=dry_run)
        source_groups = self._collect_merge_source_groups(provider, selected_titles)

        engine = MultiNotebookConsolidationEngine()
        result = engine.consolidate_multi_notebooks(
            source_notebooks=source_groups,
            target_notebook_name=dest_title,
            target_provider=provider,
            dry_run=dry_run,
        )

        self.last_merge_result = result
        if not dry_run and result.bundles:
            self.state.consolidated_bundles = result.bundles
        msg = (
            f"Multi-notebook merge -> '{result.target_notebook_name}' "
            f"(dry_run={result.dry_run}): bundles={len(result.bundles)}, "
            f"savings={result.word_count_savings}w, "
            f"bundle_reduction={result.bundle_count_reduction}, "
            f"uploaded={len(result.uploaded_doc_ids)}."
        )
        self._merge_status = msg
        if update_ui:
            if status_text is not None:
                status_text.value = msg
            self.update_page()
        return result

    def _build_compact_merge_tab(self) -> ft.Control:
        inventory_status = ft.Text(self._live_inventory_status, italic=True)
        self._live_inventory_column = ft.Column(spacing=6)
        self._render_inventory_controls()

        def _on_target_notebook_title_change(e: Any) -> None:  # noqa: ANN401
            val = (getattr(e.control, "value", None) or "").strip()
            self._compaction_notebook_title = val
            selected_nb = next(
                (nb for nb in self.live_notebooks if nb.get("id") == self.selected_notebook_id),
                None,
            )
            if selected_nb is None or selected_nb.get("title", "").strip() != val:
                self.selected_notebook_id = None
                self._render_inventory_controls()
            self.update_page()

        notebook_field = ft.TextField(
            label="Target Notebook Title",
            value=self._compaction_notebook_title,
            on_change=_on_target_notebook_title_change,
        )
        self._target_notebook_field = notebook_field

        dry_run_chk = ft.Checkbox(
            label="Dry-Run Preview Only",
            value=self._compaction_dry_run,
            on_change=lambda e: setattr(self, "_compaction_dry_run", bool(e.control.value)),
        )
        compaction_status = ft.Text(self._compaction_status, italic=True)

        source_notebooks_field = ft.TextField(
            label="Source Notebooks (comma-separated)",
            value=self._merge_source_notebooks,
            on_change=lambda e: setattr(self, "_merge_source_notebooks", e.control.value or ""),
        )
        self._source_notebooks_field = source_notebooks_field

        dest_notebook_field = ft.TextField(
            label="Destination Notebook Title",
            value=self._merge_dest_notebook,
            on_change=lambda e: setattr(self, "_merge_dest_notebook", e.control.value or ""),
        )

        overwrite_chk = ft.Checkbox(
            label="Allow Overwrite / Ignore Destination Collision",
            value=self._merge_allow_overwrite,
            on_change=lambda e: setattr(self, "_merge_allow_overwrite", bool(e.control.value)),
        )

        merge_status = ft.Text(self._merge_status, italic=True)

        return ft.Column(
            controls=[
                ft.Text("Live Notebook Inventory", weight=ft.FontWeight.BOLD),
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Refresh Notebooks",
                            icon=ft.Icons.REFRESH,
                            on_click=lambda _e: self._on_refresh_notebooks_clicked(
                                inventory_status
                            ),
                        ),
                    ],
                ),
                inventory_status,
                self._live_inventory_column,
                ft.Divider(),
                ft.Text("Single-Notebook Compaction", weight=ft.FontWeight.BOLD),
                notebook_field,
                dry_run_chk,
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Preview Compaction",
                            icon=ft.Icons.COMPRESS,
                            on_click=lambda _e: self._on_compact_notebook(
                                notebook_field.value or "",
                                dry_run=bool(dry_run_chk.value),
                                status_text=compaction_status,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Execute Compaction",
                            icon=ft.Icons.ARCHIVE,
                            on_click=lambda _e: self._on_compact_notebook(
                                notebook_field.value or "",
                                dry_run=False,
                                status_text=compaction_status,
                            ),
                        ),
                    ],
                    spacing=10,
                ),
                compaction_status,
                ft.Divider(),
                ft.Text("Multi-Notebook Consolidation", weight=ft.FontWeight.BOLD),
                source_notebooks_field,
                dest_notebook_field,
                overwrite_chk,
                ft.Row(
                    controls=[
                        ft.FilledButton(
                            "Preview Multi-Notebook Merge",
                            icon=ft.Icons.CALL_MERGE,
                            on_click=lambda _e: self._on_merge_notebooks(
                                source_notebooks_field.value or "",
                                dest_notebook_field.value or "",
                                dry_run=bool(dry_run_chk.value),
                                status_text=merge_status,
                            ),
                        ),
                        ft.OutlinedButton(
                            "Execute Multi-Notebook Merge",
                            icon=ft.Icons.MERGE,
                            on_click=lambda _e: self._on_merge_notebooks(
                                source_notebooks_field.value or "",
                                dest_notebook_field.value or "",
                                dry_run=False,
                                status_text=merge_status,
                            ),
                        ),
                    ],
                    spacing=10,
                ),
                merge_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _resolve_provider_for_compaction(self, *, dry_run: bool) -> TargetProvider | None:
        custom_provider = self.target_provider or getattr(self.app, "_target_provider", None)
        if custom_provider is not None:
            return custom_provider  # type: ignore[no-any-return]
        if dry_run:
            return None
        gateway = getattr(self.app, "_target_gateway", None)
        if self.state.target_backend == "NotebookLM" and gateway is None:
            return None
        return build_target_provider(
            self.state.target_backend,
            base_url=self.state.target_endpoint,
            api_key=self.state.target_api_key,
            vault_dir=self._effective_obsidian_vault_dir(),
            gateway=gateway,
        )

    def _on_compact_notebook(
        self,
        notebook_title: str,
        *,
        dry_run: bool,
        status_text: ft.Text,
    ) -> None:
        resolved_title = notebook_title.strip() or "NotebookBridge Default"
        self._compaction_notebook_title = resolved_title
        if self._target_notebook_field is not None:
            self._target_notebook_field.value = resolved_title

        matched_id: str | None = None
        for nb in self.live_notebooks:
            if nb.get("title") == resolved_title:
                matched_id = nb.get("id")
                break
        self.selected_notebook_id = matched_id

        sources = self._resolve_notebook_sources(resolved_title)

        def _task() -> CompactionResult:
            return self.sync_or_compact_selected_notebook(
                new_sources=sources,
                dry_run=dry_run,
                status_text=None,
                update_ui=False,
            )

        def _on_complete(result: CompactionResult) -> None:
            self.last_compaction_result = result
            msg = result.format_metrics_summary()
            self._compaction_status = msg
            status_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._compaction_status = status_text.value or ""

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    def _on_merge_notebooks(
        self,
        source_notebooks_csv: str,
        dest_notebook: str,
        *,
        dry_run: bool,
        status_text: ft.Text,
    ) -> None:
        self._merge_source_notebooks = source_notebooks_csv
        dest_title = dest_notebook.strip() or "Merged Notebook"
        self._merge_dest_notebook = dest_title
        allow_overwrite = bool(self._merge_allow_overwrite)

        def _task() -> MultiNotebookConsolidationResult | None:
            return self.merge_selected_notebooks(
                dest_notebook_title=dest_title,
                allow_overwrite=allow_overwrite,
                dry_run=dry_run,
                status_text=None,
                update_ui=False,
            )

        def _on_complete(result: MultiNotebookConsolidationResult | None) -> None:
            if result is None:
                status_text.value = self._merge_status
                self.update_page()
                return
            self.last_merge_result = result
            if not dry_run and result.bundles:
                self.state.consolidated_bundles = result.bundles
            msg = (
                f"Multi-notebook merge -> '{result.target_notebook_name}' "
                f"(dry_run={result.dry_run}): bundles={len(result.bundles)}, "
                f"savings={result.word_count_savings}w, "
                f"bundle_reduction={result.bundle_count_reduction}, "
                f"uploaded={len(result.uploaded_doc_ids)}."
            )
            self._merge_status = msg
            status_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._merge_status = status_text.value or ""

        self.coordinator.run_background_task(
            _task,
            page=self._page(),
            on_complete=_on_complete,
            on_error=_on_error,
        )

    # --- Tab 3: Targets & Webhooks ---

    def _build_targets_webhooks_tab(self) -> ft.Control:
        target_status = ft.Text(
            self._target_status or f"Active Target Backend: {self.state.target_backend}",
            italic=True,
        )
        backend_dropdown = ft.Dropdown(
            label="Target Backend",
            value=self.state.target_backend,
            options=[
                ft.dropdown.Option("NotebookLM"),
                ft.dropdown.Option("AnythingLLM"),
                ft.dropdown.Option("LocalRAG"),
                ft.dropdown.Option("Obsidian"),
            ],
            on_select=lambda e: self._on_backend_change(
                getattr(e, "data", None) or e.control.value or "NotebookLM",
                target_status,
            ),
        )
        endpoint_field = ft.TextField(
            label="Target Endpoint URL",
            value=self.state.target_endpoint,
            on_change=lambda e: setattr(self.state, "target_endpoint", e.control.value or ""),
        )
        api_key_field = ft.TextField(
            label="Target API Key",
            value=self.state.target_api_key,
            password=True,
            can_reveal_password=True,
            on_change=lambda e: setattr(self.state, "target_api_key", e.control.value or ""),
        )
        obsidian_vault_field = ft.TextField(
            label="Obsidian Vault Directory",
            value=str(self._effective_obsidian_vault_dir()),
            on_change=lambda e: self._on_obsidian_vault_change(e.control.value or ""),
        )

        sync_ctrls = _SyncControls(
            backend_dropdown=backend_dropdown,
            endpoint_field=endpoint_field,
            api_key_field=api_key_field,
            obsidian_vault_field=obsidian_vault_field,
        )

        webhook_url_field = ft.TextField(
            label="Webhook Relay Endpoint URL",
            value=self._webhook_url,
            on_change=lambda e: setattr(self, "_webhook_url", e.control.value or ""),
        )
        webhook_secret_field = ft.TextField(
            label="Webhook HMAC Secret",
            value=self._webhook_secret,
            password=True,
            can_reveal_password=True,
            on_change=lambda e: setattr(self, "_webhook_secret", e.control.value or ""),
        )
        webhook_status = ft.Text(self._webhook_status, italic=True)

        return ft.Column(
            controls=[
                backend_dropdown,
                endpoint_field,
                api_key_field,
                obsidian_vault_field,
                ft.FilledButton(
                    "Execute Sync Pipeline",
                    icon=ft.Icons.SYNC,
                    on_click=lambda _e: self._on_execute_sync(sync_ctrls, target_status),
                ),
                target_status,
                ft.Divider(),
                ft.Text("Webhook Relay Configuration", weight=ft.FontWeight.BOLD),
                webhook_url_field,
                webhook_secret_field,
                ft.Row(
                    controls=[
                        ft.OutlinedButton(
                            "Register Webhook",
                            icon=ft.Icons.ADD_LINK,
                            on_click=lambda _e: self._on_register_webhook(
                                webhook_url_field,
                                webhook_secret_field.value or "",
                                webhook_status,
                            ),
                        ),
                        ft.FilledButton(
                            "Test Webhook Relay",
                            icon=ft.Icons.SEND,
                            on_click=lambda _e: self._on_test_webhook(webhook_status),
                        ),
                    ],
                    spacing=10,
                ),
                webhook_status,
            ],
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            expand=True,
        )

    def _on_obsidian_vault_change(self, raw_val: str) -> None:
        cleaned = raw_val.strip()
        default_dir = str(self.state.downloads_dir / "obsidian_vault")
        if not cleaned or cleaned == default_dir:
            self._obsidian_vault_dir_override = None
        else:
            self._obsidian_vault_dir_override = Path(cleaned).expanduser()

    def _on_backend_change(self, backend: str, status_text: ft.Text) -> None:
        self.state.target_backend = backend
        msg = f"Active Target Backend: {backend}"
        self._target_status = msg
        status_text.value = msg
        self.update_page()

    @staticmethod
    def _upload_bundles_worker(
        job: _SyncJob,
    ) -> tuple[dict[str, Any], list[ConsolidatedSource], list[tuple[str, ContentHash, str]]]:
        working_bundles = job.bundles
        if job.consolidate_first:
            working_bundles = ConsolidationService(default_max_words=job.max_words).consolidate(
                job.docs,
                notebook_name=f"NotebookBridge {job.backend}",
                max_words=job.max_words,
                mode=job.mode,
            )

        provider = build_target_provider(
            job.backend,
            base_url=job.endpoint,
            api_key=job.api_key,
            vault_dir=job.vault_dir,
            gateway=job.gateway,
        )
        registry = TargetProviderRegistry()
        registry.register(provider)

        notebook_title = f"NotebookBridge {job.backend}"
        job.state_dir.mkdir(parents=True, exist_ok=True)
        state_file = job.state_dir / "state.json"
        state_repo = AtomicJsonStateRepository(state_file)
        uploaded: list[dict[str, str]] = []
        registrations: list[tuple[str, ContentHash, str]] = []

        for bundle in working_bundles:
            bundle_doc = SourceDocument(
                id=bundle.id,
                title=bundle.title,
                content=bundle.content,
                metadata=ContextMetadata(title=bundle.title, is_local=True),
                content_hash=bundle.composite_hash,
            )
            remote_nb_id, remote_doc_id = registry.auto_create_and_upload(
                provider.target_name(),
                notebook_title,
                bundle_doc,
            )
            content_hash = bundle.composite_hash or ContentHash.from_payload(bundle.content)
            job.state_snapshot.register_source(
                source_id=bundle.id,
                content_hash=content_hash,
                notebooklm_id=remote_doc_id,
            )
            registrations.append((bundle.id, content_hash, remote_doc_id))
            uploaded.append(
                {
                    "bundle_id": bundle.id,
                    "notebook_id": remote_nb_id,
                    "remote_doc_id": remote_doc_id,
                }
            )

        state_repo.save(job.state_snapshot)
        summary: dict[str, Any] = {
            "status": "completed",
            "bundles_count": len(working_bundles),
            "uploaded": uploaded,
            "state_file": str(state_file),
        }
        return summary, working_bundles, registrations

    def _on_execute_sync(self, sync_ctrls: _SyncControls, target_status: ft.Text) -> None:
        backend = str(sync_ctrls.backend_dropdown.value or self.state.target_backend)
        endpoint = str(sync_ctrls.endpoint_field.value or "")
        api_key = str(sync_ctrls.api_key_field.value or "")
        self.state.target_backend = backend
        self.state.target_endpoint = endpoint
        self.state.target_api_key = api_key
        self._on_obsidian_vault_change(sync_ctrls.obsidian_vault_field.value or "")

        has_raw = self._has_raw_sources()
        use_custom_vault = backend == "Obsidian" and self._obsidian_vault_dir_override is not None
        gateway = getattr(self.app, "_target_gateway", None)
        existing_bundles = list(self.state.consolidated_bundles)

        def _finish_status(summary: dict[str, Any]) -> None:
            msg = (
                f"Sync {summary['status']} ({backend}): "
                f"{summary['bundles_count']} bundle(s) processed."
            )
            self._target_status = msg
            target_status.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, target_status)
            self._target_status = target_status.value or ""

        if (not has_raw and existing_bundles) or (has_raw and use_custom_vault):
            consolidate_first = has_raw and use_custom_vault
            sync_job = _SyncJob(
                bundles=existing_bundles,
                docs=self._resolve_working_documents() if consolidate_first else [],
                consolidate_first=consolidate_first,
                backend=backend,
                endpoint=endpoint,
                api_key=api_key,
                vault_dir=self._effective_obsidian_vault_dir(),
                gateway=gateway,
                state_dir=self.state.state_dir,
                max_words=self.state.max_words,
                mode=self.state.consolidation_mode,
                state_snapshot=IngestionState(entries=dict(self.state.ingestion_state.entries)),
            )

            def _on_upload_complete(
                res: tuple[
                    dict[str, Any],
                    list[ConsolidatedSource],
                    list[tuple[str, ContentHash, str]],
                ],
            ) -> None:
                summary, updated_bundles, registrations = res
                self.state.consolidated_bundles = updated_bundles
                for source_id, content_hash, remote_doc_id in registrations:
                    self.state.ingestion_state.register_source(
                        source_id=source_id,
                        content_hash=content_hash,
                        notebooklm_id=remote_doc_id,
                    )
                _finish_status(summary)

            try:
                self.coordinator.run_background_task(
                    self._upload_bundles_worker,
                    sync_job,
                    page=self._page(),
                    on_complete=_on_upload_complete,
                    on_error=_on_error,
                )
            except Exception as exc:  # noqa: BLE001
                _on_error(exc)
            return

        try:
            self.coordinator.run_background_task(
                self.coordinator.run_ingestion,
                self.state,
                target_gateway=gateway,
                page=self._page(),
                on_complete=_finish_status,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)

    def _on_register_webhook(
        self,
        url_field: ft.TextField,
        secret: str,
        status_text: ft.Text,
    ) -> None:
        cleaned_url = (url_field.value or "").strip()
        parsed = urlparse(cleaned_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            url_field.error = "Enter a valid http:// or https:// webhook URL."
            self.record_error(ValidationError(url_field.error), status_text)
            self._webhook_status = status_text.value or ""
            return

        url_field.error = None
        self._webhook_url = cleaned_url
        self._webhook_secret = secret
        self.webhook_hub.add_endpoint(cleaned_url, secret=secret or None)
        endpoints = self.webhook_hub.get_endpoints()
        msg = f"Registered webhook endpoint '{cleaned_url}' ({len(endpoints)} total)."
        self._webhook_status = msg
        status_text.value = msg
        self.update_page()

    def _on_test_webhook(self, status_text: ft.Text) -> None:
        endpoints = self.webhook_hub.get_endpoints()
        if not endpoints:
            self.record_error(
                ValidationError("Register at least one webhook endpoint before testing."),
                status_text,
            )
            self._webhook_status = status_text.value or ""
            return

        event = self.webhook_hub.create_event(
            event_type="webhook.test",
            payload={
                "backend": self.state.target_backend,
                "bundles_count": len(self.state.consolidated_bundles),
                "message": "NotebookBridge webhook test",
            },
        )
        hub = self.webhook_hub

        def _task() -> list[WebhookDispatchResult]:
            results = hub.dispatch_event(event)
            failures = [r for r in results if not r.success]
            if failures:
                detail = "; ".join(f"{f.endpoint_url}: {f.error}" for f in failures)
                raise WebhookRelayError(detail)
            return results

        def _on_complete(results: list[WebhookDispatchResult]) -> None:
            summary = ", ".join(f"{r.endpoint_url} (HTTP {r.status_code})" for r in results)
            msg = f"Webhook delivered ({event.event_id}): {summary}"
            self._webhook_status = msg
            status_text.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, status_text)
            self._webhook_status = status_text.value or ""

        try:
            self.coordinator.run_background_task(
                _task,
                page=self._page(),
                on_complete=_on_complete,
                on_error=_on_error,
            )
        except Exception as exc:  # noqa: BLE001
            _on_error(exc)
