"""Process & Targets workspace builder."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.webhook_relay import (
    WebhookDispatchResult,
    WebhookRelayError,
    WebhookRelayHub,
)
from notebookbridge.domain.exceptions import ContentLossBlockedError, ValidationError
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument, TopicCluster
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

        scrub_btn = ft.OutlinedButton(
            "Scrub & Deduplicate",
            icon=ft.Icons.CLEANING_SERVICES,
            on_click=lambda _e: self._on_scrub_and_deduplicate(clean_prune_status),
        )
        prune_btn = ft.FilledButton(
            "Apply Pruning & Guardrail",
            icon=ft.Icons.CONTENT_CUT,
            on_click=lambda _e: self._on_apply_pruning(
                min_words_field=min_words_field,
                max_boilerplate_field=max_boilerplate_field,
                min_relevance_field=min_relevance_field,
                status_text=clean_prune_status,
            ),
        )
        cluster_btn = ft.OutlinedButton(
            "Cluster Sources",
            icon=ft.Icons.HUB,
            on_click=lambda _e: self._on_cluster_sources(
                similarity_field,
                cluster_summary_text,
            ),
        )
        consolidate_btn = ft.FilledButton(
            "Consolidate Bundles",
            icon=ft.Icons.MERGE_TYPE,
            on_click=lambda _e: self._on_consolidate_bundles(
                max_words_field=max_words_field,
                target_capacity_field=target_capacity_field,
                summary_text=consolidation_summary_text,
            ),
        )

        return ft.Column(
            controls=[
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

    def _on_scrub_and_deduplicate(self, status_text: ft.Text) -> None:
        docs = self._resolve_working_documents()

        def _task() -> tuple[list[SourceDocument], int, int]:
            working = list(docs)
            initial_count = len(working)
            if self._enable_boilerplate_filter:
                bf = BoilerplateFilter()
                cleaned_docs: list[SourceDocument] = []
                for doc in working:
                    if "<" in doc.content and ">" in doc.content:
                        cleaned_text = bf.clean_html(doc.content, doc.url or None)
                        cleaned_docs.append(replace(doc, content=cleaned_text))
                    else:
                        cleaned_docs.append(doc)
                working = cleaned_docs

            state_dups = 0
            if self._enable_deduplication:
                dedup_svc = DeduplicationService()
                non_state_docs: list[SourceDocument] = []
                for doc in working:
                    if dedup_svc.is_duplicate(doc, self.state.ingestion_state):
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
        *,
        min_words_field: ft.TextField,
        max_boilerplate_field: ft.TextField,
        min_relevance_field: ft.TextField,
        status_text: ft.Text,
    ) -> None:
        try:
            min_words = self._parse_optional_int(min_words_field, self._min_word_count_str)
            max_bp = self._parse_optional_float(
                max_boilerplate_field, self._max_boilerplate_ratio_str
            )
            min_rel = self._parse_optional_float(min_relevance_field, self._min_relevance_str)
        except ValidationError as exc:
            self.record_error(exc, status_text)
            self._clean_prune_status = status_text.value or ""
            return

        blacklist = [d.strip() for d in self._domain_blacklist.split(",") if d.strip()]
        patterns = [p.strip() for p in self._noise_patterns_str.split(",") if p.strip()]
        docs = self._resolve_working_documents()
        force_prune = self._force_prune
        query = self._prune_query.strip()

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
        try:
            threshold = self._parse_optional_float(similarity_field, self._similarity_threshold_str)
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
        *,
        max_words_field: ft.TextField,
        target_capacity_field: ft.TextField,
        summary_text: ft.Text,
    ) -> None:
        try:
            max_words = self._parse_optional_int(
                max_words_field, str(max_words_field.value or self.state.max_words), minimum=1
            )
            target_capacity = self._parse_optional_int(
                target_capacity_field, self._target_capacity_str, minimum=1
            )
        except ValidationError as exc:
            self.record_error(exc, summary_text)
            self._consolidation_summary = summary_text.value or ""
            return

        resolved_max_words = max_words or self.state.max_words
        resolved_capacity = target_capacity or 50
        self.state.max_words = resolved_max_words
        mode = self.state.consolidation_mode
        docs = self._resolve_working_documents()
        use_stream = self._use_streaming_compactor
        use_optimizer = self._use_bundle_optimizer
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

    def _build_compact_merge_tab(self) -> ft.Control:
        notebook_field = ft.TextField(
            label="Target Notebook Title",
            value=self._compaction_notebook_title,
            on_change=lambda e: setattr(self, "_compaction_notebook_title", e.control.value or ""),
        )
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
        dest_notebook_field = ft.TextField(
            label="Destination Notebook Title",
            value=self._merge_dest_notebook,
            on_change=lambda e: setattr(self, "_merge_dest_notebook", e.control.value or ""),
        )
        merge_status = ft.Text(self._merge_status, italic=True)

        return ft.Column(
            controls=[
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
        sources = self._resolve_notebook_sources(resolved_title)
        backups_dir = self.state.downloads_dir / "backups"
        max_words = self.state.max_words
        state_file = self.state.state_dir / "state.json"

        def _task() -> CompactionResult:
            provider = self._resolve_provider_for_compaction(dry_run=dry_run)
            self.compaction_engine.state_repository = (
                None if dry_run else AtomicJsonStateRepository(state_file)
            )
            return self.compaction_engine.compact_notebook(
                notebook_name=resolved_title,
                target_provider=provider,
                dry_run=dry_run,
                archive_dir=backups_dir,
                sources=sources,
                max_words=max_words,
            )

        def _on_complete(result: CompactionResult) -> None:
            self.last_compaction_result = result
            backup_note = f", backup={result.backup_path}" if result.backup_path else ""
            msg = (
                f"Compaction '{result.notebook_name}' (dry_run={dry_run}): "
                f"original={result.original_word_count}w, "
                f"compacted={result.compacted_word_count}w, "
                f"savings={result.word_count_savings}w, bundles={result.compacted_bundle_count}, "
                f"bundle_reduction={result.bundle_count_reduction}, "
                f"remote_synced={result.remote_synced}{backup_note}."
            )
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
        names = [n.strip() for n in source_notebooks_csv.split(",") if n.strip()]
        if not names and len(self._notebook_groups) >= _MIN_MERGE_NOTEBOOKS:
            names = list(self._notebook_groups.keys())
        dest_title = dest_notebook.strip() or "Merged Notebook"

        def _task() -> MultiNotebookConsolidationResult:
            if len(names) < _MIN_MERGE_NOTEBOOKS:
                msg = "Provide at least 2 comma-separated source notebooks for consolidation."
                raise ValidationError(msg)
            source_groups = [
                {"name": nb_name, "documents": self._resolve_notebook_sources(nb_name)}
                for nb_name in names
            ]
            provider = self._resolve_provider_for_compaction(dry_run=dry_run)
            engine = MultiNotebookConsolidationEngine()
            return engine.consolidate_multi_notebooks(
                source_notebooks=source_groups,
                target_notebook_name=dest_title,
                target_provider=provider,
                dry_run=dry_run,
            )

        def _on_complete(result: MultiNotebookConsolidationResult) -> None:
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
                    on_click=lambda _e: self._on_execute_sync(target_status),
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

    def _upload_preconsolidated_bundles(self) -> dict[str, Any]:
        bundles = list(self.state.consolidated_bundles)
        gateway = getattr(self.app, "_target_gateway", None)
        provider = build_target_provider(
            self.state.target_backend,
            base_url=self.state.target_endpoint,
            api_key=self.state.target_api_key,
            vault_dir=self._effective_obsidian_vault_dir(),
            gateway=gateway,
        )
        registry = TargetProviderRegistry()
        registry.register(provider)

        notebook_title = f"NotebookBridge {self.state.target_backend}"
        self.state.state_dir.mkdir(parents=True, exist_ok=True)
        state_file = self.state.state_dir / "state.json"
        state_repo = AtomicJsonStateRepository(state_file)
        uploaded: list[dict[str, str]] = []

        for bundle in bundles:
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
            self.state.ingestion_state.register_source(
                source_id=bundle.id,
                content_hash=content_hash,
                notebooklm_id=remote_doc_id,
            )
            uploaded.append(
                {
                    "bundle_id": bundle.id,
                    "notebook_id": remote_nb_id,
                    "remote_doc_id": remote_doc_id,
                }
            )

        state_repo.save(self.state.ingestion_state)
        return {
            "status": "completed",
            "bundles_count": len(bundles),
            "uploaded": uploaded,
            "state_file": str(state_file),
        }

    def _on_execute_sync(self, target_status: ft.Text) -> None:
        has_raw = self._has_raw_sources()
        use_custom_vault = (
            self.state.target_backend == "Obsidian"
            and self._obsidian_vault_dir_override is not None
        )

        def _on_complete(summary: dict[str, Any]) -> None:
            msg = (
                f"Sync {summary['status']} ({self.state.target_backend}): "
                f"{summary['bundles_count']} bundle(s) processed."
            )
            self._target_status = msg
            target_status.value = msg
            self.update_page()

        def _on_error(exc: BaseException) -> None:
            self.record_error(exc, target_status)
            self._target_status = target_status.value or ""

        try:
            if not has_raw and self.state.consolidated_bundles:
                self.coordinator.run_background_task(
                    self._upload_preconsolidated_bundles,
                    page=self._page(),
                    on_complete=_on_complete,
                    on_error=_on_error,
                )
            elif has_raw and use_custom_vault:
                docs = self._resolve_working_documents()
                self.state.consolidated_bundles = ConsolidationService(
                    default_max_words=self.state.max_words
                ).consolidate(
                    docs,
                    notebook_name=f"NotebookBridge {self.state.target_backend}",
                    max_words=self.state.max_words,
                    mode=self.state.consolidation_mode,
                )
                self.coordinator.run_background_task(
                    self._upload_preconsolidated_bundles,
                    page=self._page(),
                    on_complete=_on_complete,
                    on_error=_on_error,
                )
            else:
                self.coordinator.run_background_task(
                    self.coordinator.run_ingestion,
                    self.state,
                    target_gateway=getattr(self.app, "_target_gateway", None),
                    page=self._page(),
                    on_complete=_on_complete,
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
        if not cleaned_url.startswith(("http://", "https://")):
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

        def _task() -> list[WebhookDispatchResult]:
            results = self.webhook_hub.dispatch_event(event)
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
