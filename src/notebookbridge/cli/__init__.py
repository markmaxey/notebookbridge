"""CLI entrypoint dispatcher for NotebookLM ingestion pipeline."""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import importlib
import ipaddress
import json
import math
import os
import sys
import threading
import webbrowser
from collections.abc import Callable, Sequence  # noqa: TC003
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from notebookbridge.domain.exceptions import (
    ConsolidationError,
    DomainError,
    MetadataAuditError,
    StateError,
    ValidationError,
)
from notebookbridge.domain.models import (
    ConsolidatedSource,
    MutationMetrics,
    SourceCapacityMetric,
    SourceDocument,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.domain.watchlist import WatchlistSourceKind

if TYPE_CHECKING:
    from notebookbridge.adapters.webhook_relay import WebhookRelayHub
    from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
    from notebookbridge.services.notebook_compaction import CompactionResult
    from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
    from notebookbridge.services.source_library import SourceLibraryService
    from notebookbridge.services.sync_ledger import SyncLedgerService
    from notebookbridge.services.target_pull import PullConflictPolicy
    from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

__all__ = ["GitHubBugReporter", "create_bug_report", "main"]


def __getattr__(name: str) -> Any:  # noqa: ANN401
    """Lazily expose bug_reporter symbols without eager top-level imports."""
    if name in ("GitHubBugReporter", "create_bug_report"):
        mod = importlib.import_module("notebookbridge.cli.bug_reporter")
        return getattr(mod, name)
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)


class AppendOrExtendAction(argparse.Action):
    """Custom action supporting both multiple flags and space-separated values."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        _ = (parser, option_string)
        items = list(getattr(namespace, self.dest, None) or [])
        if isinstance(values, list | tuple):
            items.extend(values)
        elif values is not None:
            items.append(values)
        setattr(namespace, self.dest, items)


def _add_health_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    health_parser = subparsers.add_parser(
        "health", help="Run unified system preflight health and disk checks"
    )
    health_parser.add_argument(
        "--json", action="store_true", help="Output health report in JSON format"
    )
    health_parser.add_argument(
        "--workspace-dir", default=None, help="Target workspace directory for health probe"
    )
    health_parser.add_argument(
        "--state-dir", default=None, help="Target state directory for health probe"
    )
    health_parser.add_argument(
        "--downloads-dir", default=None, help="Target downloads directory for health probe"
    )
    health_parser.add_argument(
        "--user-data-dir", default=None, help="Target Playwright user data directory"
    )
    health_parser.add_argument(
        "--network-timeout", type=float, default=1.0, help="Network timeout in seconds"
    )


def _add_library_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    library_parser = subparsers.add_parser(
        "library", help="Manage local source library, metadata filtering, and notebook sync"
    )
    lib_subparsers = library_parser.add_subparsers(
        dest="library_command", help="Library subcommands"
    )

    # list
    list_parser = lib_subparsers.add_parser("list", help="List and filter source library documents")
    list_parser.add_argument("--query", "-q", default="", help="Search query string")
    list_parser.add_argument(
        "--location", default="", help="Filter by folder location or path prefix"
    )
    list_parser.add_argument("--type", default="", help="Filter by original content type")
    list_parser.add_argument("--notebook", default="", help="Filter by linked notebook slug")
    list_parser.add_argument("--workspace-dir", default=None, help="Workspace root directory")
    list_parser.add_argument("--state-dir", default=None, help="State root directory")
    list_parser.add_argument("--json", action="store_true", help="Output matching sources as JSON")

    # prune
    prune_parser = lib_subparsers.add_parser(
        "prune", help="Selectively remove sources from a notebook, re-packing bundles losslessly"
    )
    prune_parser.add_argument("--notebook", required=True, help="Target notebook slug")
    prune_parser.add_argument(
        "--source-id",
        nargs="+",
        action=AppendOrExtendAction,
        required=True,
        help="Source ID(s) to remove from notebook",
    )
    prune_parser.add_argument(
        "--delete-full-bundle",
        action="store_true",
        help="Delete full bundle if siblings cannot be repacked",
    )
    prune_parser.add_argument(
        "--allow-quota-swap",
        action="store_true",
        help="Allow temporary quota swap during bundle repack",
    )
    prune_parser.add_argument("--workspace-dir", default=None, help="Workspace root directory")
    prune_parser.add_argument("--state-dir", default=None, help="State root directory")
    prune_parser.add_argument(
        "--target-type", default="notebooklm", help="Target provider backend (default: notebooklm)"
    )

    # delete
    delete_parser = lib_subparsers.add_parser(
        "delete", help="Safely delete local source documents and vacuum unreferenced CAS blobs"
    )
    delete_parser.add_argument(
        "--source-id",
        nargs="+",
        action=AppendOrExtendAction,
        required=True,
        help="Source ID(s) or file paths to delete",
    )
    delete_parser.add_argument(
        "--remove-remote",
        action="store_true",
        help="Also remove sources from linked remote notebooks",
    )
    delete_parser.add_argument("--workspace-dir", default=None, help="Workspace root directory")
    delete_parser.add_argument("--state-dir", default=None, help="State root directory")
    delete_parser.add_argument(
        "--target-type", default="notebooklm", help="Target provider backend (default: notebooklm)"
    )

    # reconcile
    reconcile_parser = lib_subparsers.add_parser(
        "reconcile", help="Reconcile interrupted pending deletions and vacuum orphaned CAS blobs"
    )
    reconcile_parser.add_argument("--notebook", default=None, help="Optional target notebook slug")
    reconcile_parser.add_argument("--workspace-dir", default=None, help="Workspace root directory")
    reconcile_parser.add_argument("--state-dir", default=None, help="State root directory")
    reconcile_parser.add_argument(
        "--target-type", default="notebooklm", help="Target provider backend (default: notebooklm)"
    )


def _add_watch_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    watch_parser = subparsers.add_parser(
        "watch", help="Monitor scheduled sources, detect diffs, and generate change summaries"
    )
    watch_parser.add_argument(
        "--add",
        help="Target URI to register in watchlist",
    )
    watch_parser.add_argument(
        "--title",
        default="",
        help="Optional title for the monitored source",
    )
    watch_parser.add_argument(
        "--kind",
        default=WatchlistSourceKind.WEB_PAGE.value,
        choices=[k.value for k in WatchlistSourceKind],
        help="Monitored source kind (default: WEB_PAGE)",
    )
    watch_parser.add_argument(
        "--interval",
        type=int,
        default=3600,
        help="Polling interval in seconds (default: 3600)",
    )
    watch_parser.add_argument(
        "--notebook",
        default="default",
        help="Target notebook name (default: default)",
    )
    watch_parser.add_argument(
        "--list",
        action="store_true",
        help="List all configured watchlist entries",
    )
    watch_parser.add_argument(
        "--remove",
        help="Entry ID to remove from watchlist",
    )
    watch_parser.add_argument(
        "--run-once",
        action="store_true",
        help="Execute immediate monitoring cycle across enabled entries",
    )
    watch_parser.add_argument(
        "--summarize",
        action="store_true",
        help="Generate What's New change summaries for detected updates",
    )
    watch_parser.add_argument(
        "--watchlist-file",
        default="watchlist.json",
        help="Path to watchlist JSON repository (default: watchlist.json)",
    )
    watch_parser.add_argument(
        "--archive-dir",
        default="./whats_new_summaries",
        help="Directory to archive What's New Markdown summaries (default: ./whats_new_summaries)",
    )
    watch_parser.add_argument(
        "--webhook-url",
        help="Optional webhook URL to dispatch summary alerts to",
    )
    watch_parser.add_argument(
        "--webhook-secret",
        default="",
        help="Optional HMAC signing secret for webhook dispatch",
    )
    watch_parser.add_argument(
        "--install-schedule",
        action="store_true",
        help="Install background OS sync schedule",
    )
    watch_parser.add_argument(
        "--uninstall-schedule",
        action="store_true",
        help="Uninstall background OS sync schedule",
    )
    watch_parser.add_argument(
        "--schedule-status",
        action="store_true",
        help="Display OS background sync schedule status",
    )
    watch_parser.add_argument(
        "--schedule-frequency",
        choices=["hourly", "daily", "weekly"],
        default="daily",
        help="Frequency for OS background schedule (default: daily)",
    )


def _add_setup_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    setup_parser = subparsers.add_parser(
        "setup", help="Initialize, inspect, configure, or reset zero-PII config.json setup"
    )
    setup_parser.add_argument(
        "--config-path",
        default=None,
        help=(
            "Optional path to config.json "
            "(defaults to NOTEBOOKBRIDGE_CONFIG_PATH or ~/.notebookbridge/config.json)"
        ),
    )
    setup_parser.add_argument(
        "--zero-pii",
        action="store_true",
        help="Initialize minimal zero-PII local setup without requiring an email address",
    )
    setup_parser.add_argument(
        "--show",
        action="store_true",
        help="Display current config.json safely with sensitive fields redacted",
    )
    setup_parser.add_argument(
        "--profile-name",
        default=None,
        help="Optional local profile display name (blank for Anonymous Local)",
    )
    setup_parser.add_argument(
        "--workspace-dir",
        default=None,
        help="Writable workspace directory for per-notebook outputs",
    )
    setup_parser.add_argument(
        "--state-dir",
        default=None,
        help="Writable directory for ingestion state files",
    )
    setup_parser.add_argument(
        "--downloads-dir",
        default=None,
        help="Writable directory for downloaded artifacts",
    )
    setup_parser.add_argument(
        "--reset",
        action="store_true",
        help="Non-destructively reset config.json while preserving state.json and notebooks/",
    )


def _add_recommend_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    recommend_parser = subparsers.add_parser(
        "recommend", help="Discover and rank related web resources for a topic or source set"
    )
    recommend_parser.add_argument(
        "--topic",
        default="",
        help="Topic description or research prompt for context-aware recommendations",
    )
    recommend_parser.add_argument(
        "--source-file",
        default=None,
        help="Optional JSON, Markdown, or text source file providing notebook context",
    )
    recommend_parser.add_argument(
        "--seed-url",
        action="append",
        default=[],
        help="Optional seed/external URL to include in discovery (repeatable)",
    )
    recommend_parser.add_argument(
        "--max-results",
        type=int,
        default=10,
        help="Maximum number of recommendations to return (default: 10)",
    )
    recommend_parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit recommendations as machine-readable JSON",
    )


def _add_merge_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    merge_parser = subparsers.add_parser(
        "merge", help="Merge and deduplicate 2+ source notebooks into a destination notebook"
    )
    merge_parser.add_argument(
        "--source",
        action="append",
        default=[],
        help="Source notebook directory or JSON file to merge (repeat 2+ times)",
    )
    merge_parser.add_argument(
        "--dest",
        required=True,
        help="Destination notebook name",
    )
    merge_parser.add_argument(
        "--allow-overwrite",
        action="store_true",
        help="Allow overwriting an existing destination notebook name",
    )
    merge_parser.add_argument(
        "--to-disk",
        action="store_true",
        help="Export merged bundles to isolated <workspace_dir>/notebooks/<slug>/ directory",
    )
    merge_parser.add_argument(
        "--to-obsidian",
        action="store_true",
        help="Export merged bundles to Obsidian vault subfolder <vault_dir>/<slug>/",
    )
    merge_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview merge metrics and unextractable warnings without writing files",
    )
    merge_parser.add_argument(
        "--workspace-dir",
        default=None,
        help="Workspace root directory for --to-disk exports",
    )
    merge_parser.add_argument(
        "--vault-dir",
        default=None,
        help="Obsidian vault root directory for --to-obsidian exports",
    )
    merge_parser.add_argument(
        "--auto-fix-metadata",
        action="store_true",
        help="Automatically repair fixable metadata discrepancies before merging",
    )


def _add_pull_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    pull_parser = subparsers.add_parser(
        "pull",
        help="Pull sources from NotebookLM, Obsidian, AnythingLLM, or Local RAG",
    )
    pull_parser.add_argument(
        "--target",
        default="notebooklm",
        help="Target provider backend (notebooklm, obsidian, anythingllm, localrag)",
    )
    pull_parser.add_argument(
        "--source",
        required=True,
        help="Remote notebook ID/name, Obsidian vault subfolder, workspace slug, or collection ID",
    )
    pull_parser.add_argument(
        "--folder",
        default="",
        help="Relative Library Folder subdirectory under workspace",
    )
    pull_parser.add_argument(
        "--conflict-policy",
        choices=["keep_both", "overwrite", "overwrite_local", "skip"],
        default="keep_both",
        help="Conflict resolution policy for concurrent edits (default: keep_both)",
    )
    pull_parser.add_argument(
        "--auto-fix-metadata",
        action="store_true",
        help="Automatically repair fixable metadata discrepancies during pull audit",
    )
    pull_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview pull classification without writing files or mutating ledger",
    )
    pull_parser.add_argument("--workspace-dir", default=None, help="Workspace root directory")
    pull_parser.add_argument("--state-dir", default=None, help="State root directory")
    pull_parser.add_argument("--vault-dir", default=None, help="Obsidian vault root directory")
    pull_parser.add_argument(
        "--endpoint", default="", help="REST endpoint URL for AnythingLLM or Local RAG"
    )
    pull_parser.add_argument("--api-key", default="", help="API key for AnythingLLM")
    pull_parser.add_argument(
        "--user-data-dir",
        default="~/.config/notebooklm/playwright",
        help="Persistent Playwright user data directory for NotebookLM pulls",
    )
    pull_parser.add_argument("--json", action="store_true", help="Output pull summary as JSON")


def _add_backup_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    backup_parser = subparsers.add_parser(
        "backup", help="Back up notebook sources into isolated notebooks/<notebook_slug>/ storage"
    )
    backup_parser.add_argument(
        "--notebook",
        "--notebook-name",
        dest="notebook",
        required=True,
        help="Target notebook name",
    )
    backup_parser.add_argument(
        "--source-dir",
        default=None,
        help="Directory containing source files to back up",
    )
    backup_parser.add_argument(
        "--source-file",
        default=None,
        help="Single JSON, Markdown, or text source file to back up",
    )
    backup_parser.add_argument(
        "--backup-dir",
        default=None,
        help="Root directory where notebooks/<notebook_slug>/ backup will be written",
    )
    backup_parser.add_argument(
        "--to-obsidian",
        action="store_true",
        help="Also export backup notes into an Obsidian vault subfolder",
    )
    backup_parser.add_argument(
        "--vault-dir",
        default=None,
        help="Obsidian vault root directory for --to-obsidian exports",
    )


def _add_consolidate_subparser(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    consolidate_parser = subparsers.add_parser(
        "consolidate", help="Consolidate source documents into aggregate bundles"
    )
    consolidate_parser.add_argument(
        "--notebook-name", default="default", help="Target notebook name"
    )
    consolidate_parser.add_argument(
        "--max-words", type=int, default=500_000, help="Maximum word count per bundle"
    )
    consolidate_parser.add_argument(
        "--source-file", help="JSON file containing source document payloads"
    )
    consolidate_parser.add_argument(
        "--bookmarks",
        default=None,
        help="Path to Netscape HTML or Chrome JSON browser bookmarks file",
    )
    consolidate_parser.add_argument(
        "--compact",
        action="store_true",
        help="Execute single-notebook compaction pipeline",
    )
    consolidate_parser.add_argument(
        "--replace-in-place",
        action="store_true",
        help="Compaction mode: replace original notebook sources in-place (requires --confirm)",
    )
    consolidate_parser.add_argument(
        "--new-notebook",
        default=None,
        help="Compaction mode: destination notebook name for newly created compacted output",
    )
    consolidate_parser.add_argument(
        "--confirm",
        action="store_true",
        help="Explicitly confirm destructive operations such as --replace-in-place",
    )
    consolidate_parser.add_argument(
        "--to-disk",
        action="store_true",
        help="Export consolidated bundles to isolated <workspace_dir>/notebooks/<slug>/ directory",
    )
    consolidate_parser.add_argument(
        "--to-obsidian",
        action="store_true",
        help="Export consolidated bundles to Obsidian vault subfolder <vault_dir>/<slug>/",
    )
    consolidate_parser.add_argument(
        "--backup-dir",
        default=None,
        help="Mirror consolidated bundles to isolated <backup_dir>/notebooks/<slug>/ backup",
    )
    consolidate_parser.add_argument(
        "--workspace-dir",
        default=None,
        help="Workspace root directory for --to-disk exports",
    )
    consolidate_parser.add_argument(
        "--vault-dir",
        default=None,
        help="Obsidian vault root directory for --to-obsidian exports",
    )
    consolidate_parser.add_argument(
        "--auto-fix-metadata",
        action="store_true",
        help="Automatically repair fixable metadata discrepancies before consolidating",
    )
    consolidate_parser.add_argument(
        "--ingestion-mode",
        "--sync-mode",
        dest="ingestion_mode",
        choices=["full_sync", "incremental", "dry_run", "full-sync", "dry-run"],
        default="full_sync",
        help="Ingestion mode (full_sync, incremental, or dry_run)",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser for the NotebookBridge CLI."""
    parser = argparse.ArgumentParser(
        prog="notebookbridge",
        description="NotebookBridge Ingestion Engine CLI dispatcher.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # test-health subcommand
    health_parser = subparsers.add_parser(
        "test-health", help="Run system preflight health and disk check"
    )
    health_parser.add_argument(
        "--path", default=".", help="Target directory path for disk health check"
    )
    health_parser.add_argument(
        "--min-disk-gb", type=float, default=1.0, help="Minimum free disk space threshold in GB"
    )

    _add_consolidate_subparser(subparsers)

    # sync-state subcommand
    state_parser = subparsers.add_parser(
        "sync-state", help="Inspect or update ingestion state repository"
    )
    state_parser.add_argument(
        "--state-file", default="state.json", help="Path to state JSON repository file"
    )
    state_parser.add_argument("--source-id", help="Source ID to register or update")
    state_parser.add_argument("--content-hash", help="Content SHA-256 hash value")
    state_parser.add_argument("--notebooklm-id", help="NotebookLM remote ID")

    # bug-report subcommand
    bug_parser = subparsers.add_parser(
        "bug-report", help="Generate 1-click PII-scrubbed bug report"
    )
    bug_parser.add_argument("--error", default=None, help="Error message")
    bug_parser.add_argument("--message", default=None, help="Legacy alias for --error message")
    bug_parser.add_argument("--traceback", default="", help="Error traceback text")
    bug_parser.add_argument("--out", help="Output Markdown report file path")
    bug_parser.add_argument("--output-zip", help="Output diagnostic zip bundle path")

    # extract-notebook subcommand
    extract_parser = subparsers.add_parser(
        "extract-notebook", help="Extract notebook sources to local disk Markdown files"
    )
    extract_parser.add_argument(
        "--notebook",
        "--notebook-name",
        dest="notebook",
        default="default",
        help="Target notebook name or ID",
    )
    extract_parser.add_argument(
        "--output-dir",
        "-o",
        default="./extracted_sources",
        help="Output directory path for Markdown files",
    )
    extract_parser.add_argument(
        "--compact", action="store_true", help="Enable paragraph deduplication and compaction"
    )
    extract_parser.add_argument(
        "--max-words", type=int, default=500_000, help="Maximum word count per compacted bundle"
    )

    # gui subcommand
    gui_parser = subparsers.add_parser(
        "gui", help="Launch the Desktop & Universal Cross-Platform GUI application"
    )
    gui_parser.add_argument(
        "--mobile", action="store_true", help="Launch in mobile form-factor simulation mode"
    )
    gui_parser.add_argument(
        "--web",
        action="store_true",
        help="Serve the Flet GUI over HTTP/WebSocket in web mode",
    )
    gui_parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open a browser window in web mode",
    )
    gui_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host address to bind when launching GUI in web mode",
    )
    gui_parser.add_argument(
        "--port",
        type=int,
        default=8550,
        help="TCP port to bind when launching GUI in web mode",
    )
    gui_parser.add_argument(
        "--smoke-check",
        action="store_true",
        help="Verify GUI imports and bundled Flet icon assets without starting a UI loop",
    )
    gui_parser.add_argument(
        "--desktop-smoke-timeout",
        type=float,
        default=None,
        help="Close standalone desktop window after specified seconds for CI smoke probe",
    )

    # web-dashboard subcommand
    web_dashboard_parser = subparsers.add_parser(
        "web-dashboard", help="Launch the FastAPI WebDashboard monitoring server"
    )
    web_dashboard_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host address to bind for WebDashboard",
    )
    web_dashboard_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="TCP port to bind for WebDashboard",
    )
    web_dashboard_parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the WebDashboard URL in a browser",
    )

    # auth subcommand
    auth_parser = subparsers.add_parser(
        "auth", help="Authenticate Google NotebookLM browser session"
    )
    auth_parser.add_argument(
        "--user-data-dir",
        default="~/.config/notebooklm/playwright",
        help="Persistent Playwright user data directory for session cookies",
    )
    auth_parser.add_argument(
        "--headless",
        action="store_true",
        help="Run browser authentication in headless mode",
    )
    auth_parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Authentication wait timeout in seconds",
    )

    _add_watch_subparser(subparsers)
    _add_setup_subparser(subparsers)
    _add_recommend_subparser(subparsers)
    _add_merge_subparser(subparsers)
    _add_backup_subparser(subparsers)
    _add_health_subparser(subparsers)
    _add_library_subparser(subparsers)
    _add_pull_subparser(subparsers)

    return parser


def handle_test_health(args: argparse.Namespace) -> int:
    """Handle test-health subcommand execution."""
    validation_mod = importlib.import_module("notebookbridge.services.validation")
    try:
        validator = validation_mod.PreflightValidator(min_disk_gb=args.min_disk_gb)
        result = validator.check_environment_health(path=args.path, min_disk_gb=args.min_disk_gb)
    except (ValidationError, OSError) as exc:
        print(f"Health check failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    if result.is_valid:
        print(f"Health check passed: {_ascii_safe(result.metrics)}")
        return 0

    print(f"Health check failed: {_ascii_safe(result.errors)}", file=sys.stderr)
    return 1


def _validate_writable_dir(path_str: str) -> Path | None:
    """Resolve directory path, create it if absent, and confirm it is a writable directory."""
    if not path_str or not path_str.strip():
        return None
    try:
        target = Path(path_str).expanduser().resolve()
        if target.exists() and not target.is_dir():
            return None
        target.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError):
        return None
    return target if os.access(target, os.W_OK) else None


def _parse_json_document_items(
    raw_items: list[object],
) -> tuple[list[SourceDocument], list[str]]:
    """Parse JSON list of item dicts into SourceDocuments and skipped unextractable titles."""
    documents: list[SourceDocument] = []
    unextractable: list[str] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        ext_val = str(item.get("extractable", "true")).strip().lower()
        content_val = str(item.get("content") or "")
        if ext_val == "false" or not content_val.strip():
            name = str(item.get("title") or item.get("id") or "unextractable")
            if name not in unextractable:
                unextractable.append(name)
            continue
        documents.append(
            SourceDocument(
                id=str(item.get("id", "")),
                title=str(item.get("title", "")),
                content=content_val,
                url=str(item.get("url") or ""),
            )
        )
    return documents, unextractable


def _load_documents_from_file(path: Path) -> tuple[list[SourceDocument], list[str]]:
    """Load source documents and unextractable entries from a JSON, Markdown, or text file."""
    if path.suffix.lower() == ".json":
        try:
            with path.open(encoding="utf-8") as fh:
                raw_data = json.load(fh)
        except (json.JSONDecodeError, RecursionError) as exc:
            msg = f"Invalid JSON in source file '{path}': {exc}"
            raise ValidationError(msg) from exc
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            msg = f"Failed to read input file '{path}': {exc}"
            raise ValidationError(msg) from exc

        if isinstance(raw_data, list):
            return _parse_json_document_items(raw_data)
        if isinstance(raw_data, dict):
            raw_docs = raw_data.get("documents") or raw_data.get("sources") or []
            raw_unext = (
                raw_data.get("skipped_unextractable") or raw_data.get("unextractable_sources") or []
            )
            unext_extra = [str(u) for u in raw_unext if u] if isinstance(raw_unext, list) else []
            docs, unext = (
                _parse_json_document_items(raw_docs) if isinstance(raw_docs, list) else ([], [])
            )
            for item_name in unext_extra:
                if item_name not in unext:
                    unext.append(item_name)
            return docs, unext
        return [], []

    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        msg = f"Failed to read input file '{path}': {exc}"
        raise ValidationError(msg) from exc

    if not text.strip():
        return [], []
    return [SourceDocument(id=path.stem, title=path.stem, content=text)], []


def _load_notebook_payload(path: Path) -> dict[str, Any]:
    """Load a local notebook directory or single file into a multi-notebook payload dict."""
    if path.is_dir():
        docs: list[SourceDocument] = []
        unextractable: list[str] = []
        for entry in sorted(path.iterdir()):
            if not entry.is_file():
                continue
            if entry.name in {"state.json", "config.json"}:
                continue
            if entry.suffix.lower() not in {".md", ".txt", ".json"}:
                continue
            file_docs, file_unext = _load_documents_from_file(entry)
            docs.extend(file_docs)
            for name in file_unext:
                if name not in unextractable:
                    unextractable.append(name)
        return {
            "name": path.name,
            "documents": docs,
            "skipped_unextractable": unextractable,
        }

    file_docs, file_unext = _load_documents_from_file(path)
    return {
        "name": path.stem,
        "documents": file_docs,
        "skipped_unextractable": file_unext,
    }


def _bundles_to_source_documents(bundles: list[ConsolidatedSource]) -> list[SourceDocument]:
    """Convert consolidated bundle records into SourceDocument instances for disk export."""
    return [
        SourceDocument(id=bundle.id, title=bundle.title, content=bundle.content)
        for bundle in bundles
    ]


@dataclass(frozen=True)
class _ChainedExportOptions:
    """Options controlling chained disk, Obsidian, and backup export targets."""

    to_disk: bool = False
    to_obsidian: bool = False
    backup_dir: str | None = None
    workspace_dir: str | None = None
    vault_dir: str | None = None


def _get_config_store(config_path: str | Path | None = None) -> Any:  # noqa: ANN401
    """Lazily instantiate AppConfigStore without eager GUI package imports."""
    config_mod = importlib.import_module("notebookbridge.gui.config")
    return config_mod.AppConfigStore(config_path=config_path)


def _build_target_provider_lazy(*args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
    """Lazily invoke build_target_provider without eager GUI package imports."""
    targets_mod = importlib.import_module("notebookbridge.gui.targets")
    return targets_mod.build_target_provider(*args, **kwargs)


def _load_config_safe() -> tuple[Any, int]:
    """Safely load AppConfig, returning (None, 1) with stderr diagnostic on failure."""
    try:
        return _get_config_store().load(), 0
    except (StateError, OSError) as exc:
        print(f"[ERROR] Invalid configuration: {_ascii_safe(exc)}", file=sys.stderr)
        return None, 1


def _load_selected_bookmarks(bm_path: Path) -> list[Any]:
    """Lazily load selected bookmarks without eager GUI package imports."""
    bm_mod = importlib.import_module("notebookbridge.gui.bookmark_wizard")
    return list(
        bm_mod.get_selected_bookmarks(
            bm_mod.load_bookmark_checklist(bm_path, default_selected=True)
        )
    )


def _export_chained_targets(
    notebook_name: str,
    bundles: list[ConsolidatedSource],
    options: _ChainedExportOptions,
) -> None:
    """Export consolidated bundles to disk, Obsidian vault, and/or isolated backup directory."""
    if not (options.to_disk or options.to_obsidian or options.backup_dir):
        return

    cfg, cfg_err = _load_config_safe()
    if cfg_err != 0 or cfg is None:
        msg = "Invalid configuration during chained export."
        raise ValidationError(msg)
    ws_root = options.workspace_dir or cfg.workspace_dir
    target_nb_dir = resolve_notebook_dir(ws_root, notebook_name)
    bundle_docs = _bundles_to_source_documents(bundles)
    compaction_mod = importlib.import_module("notebookbridge.services.notebook_compaction")
    exporter = compaction_mod.LocalNotebookExporter()

    if options.to_disk and bundle_docs:
        disk_files = exporter.extract_notebook_sources(
            notebook_name_or_id=notebook_name,
            output_dir=ws_root,
            compact=False,
            sources=bundle_docs,
            isolate_notebook_dir=True,
        )
        print(f"[OK] Exported {len(disk_files)} bundle(s) to disk: {_ascii_safe(target_nb_dir)}")

    if options.to_obsidian and bundles:
        vault_root = (
            options.vault_dir or cfg.obsidian_vault_dir or str(Path(ws_root) / "obsidian_vault")
        )
        slug = sanitize_notebook_slug(notebook_name)
        obsidian_mod = importlib.import_module("notebookbridge.extractors.obsidian")
        obsidian_files = obsidian_mod.ObsidianExporter().export_vault(
            list(bundles),
            vault_dir=vault_root,
            notebook_name=notebook_name,
        )
        print(
            f"[OK] Exported {len(obsidian_files)} Obsidian note(s) to "
            f"{_ascii_safe(Path(vault_root) / slug)}"
        )

    if options.backup_dir and bundle_docs:
        backup_nb_dir = resolve_notebook_dir(options.backup_dir, notebook_name)
        backup_files = exporter.extract_notebook_sources(
            notebook_name_or_id=notebook_name,
            output_dir=options.backup_dir,
            compact=False,
            sources=bundle_docs,
            isolate_notebook_dir=True,
        )
        print(f"[OK] Backed up {len(backup_files)} bundle(s) to {_ascii_safe(backup_nb_dir)}")


def _load_consolidate_inputs(args: argparse.Namespace) -> tuple[list[SourceDocument], int]:
    """Load and validate source-file and bookmark inputs for consolidate."""
    documents: list[SourceDocument] = []
    if args.source_file:
        path = Path(args.source_file)
        if not path.is_file():
            print(
                f"[ERROR] Source file not found: {_ascii_safe(args.source_file)}",
                file=sys.stderr,
            )
            return [], 1
        try:
            loaded_docs, _ = _load_documents_from_file(path)
        except ValidationError as exc:
            print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
            return [], 1
        documents.extend(loaded_docs)

    bookmarks_arg = getattr(args, "bookmarks", None)
    if bookmarks_arg:
        bm_path = Path(bookmarks_arg)
        if not bm_path.is_file():
            print(
                f"[ERROR] Bookmarks file not found: {_ascii_safe(bookmarks_arg)}",
                file=sys.stderr,
            )
            return [], 1
        if bm_path.suffix.lower() == ".json":
            try:
                json.loads(bm_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, RecursionError, OSError, UnicodeDecodeError) as exc:
                print(
                    f"[ERROR] Invalid bookmarks file '{_ascii_safe(bookmarks_arg)}': "
                    f"{_ascii_safe(exc)}",
                    file=sys.stderr,
                )
                return [], 1
        try:
            selected = _load_selected_bookmarks(bm_path)
        except (ValidationError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(
                f"[ERROR] Failed to read bookmarks file '{_ascii_safe(bookmarks_arg)}': "
                f"{_ascii_safe(exc)}",
                file=sys.stderr,
            )
            return [], 1
        documents.extend(
            SourceDocument(
                id=item.id,
                title=item.title,
                content=f"# {item.title}\n\nFolder: {item.folder}\nURL: {item.url}\n",
                url=item.url,
            )
            for item in selected
        )
    return documents, 0


def _run_compact_consolidate_cli(
    args: argparse.Namespace,
    documents: list[SourceDocument],
    *,
    force_dry_run: bool = False,
) -> tuple[CompactionResult | None, str, int]:
    """Run compaction-mode consolidate with pre-backup traversal and config validation."""
    cfg, cfg_err = _load_config_safe()
    if cfg_err != 0 or cfg is None:
        return None, "", cfg_err

    replace_in_place = bool(getattr(args, "replace_in_place", False))
    confirm = bool(getattr(args, "confirm", False))
    new_notebook = getattr(args, "new_notebook", None)
    backup_dir = getattr(args, "backup_dir", None)
    workspace_dir = getattr(args, "workspace_dir", None)
    is_dry_run = force_dry_run or not (replace_in_place and confirm)

    ws_root = workspace_dir or cfg.workspace_dir
    try:
        resolve_notebook_dir(ws_root, args.notebook_name)
        if new_notebook:
            resolve_notebook_dir(ws_root, new_notebook)
    except ValidationError as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return None, "", 1

    compaction_mod = importlib.import_module("notebookbridge.services.notebook_compaction")
    target_mode = (
        compaction_mod.CompactionTargetMode.REPLACE_IN_PLACE
        if replace_in_place
        else compaction_mod.CompactionTargetMode.CREATE_NEW_NOTEBOOK
    )
    archive_root = backup_dir or str(Path(ws_root) / "archives")
    try:
        result = compaction_mod.SingleNotebookCompactionEngine().compact_notebook(
            notebook_name=args.notebook_name,
            sources=documents,
            max_words=args.max_words,
            dry_run=is_dry_run,
            archive_dir=None if is_dry_run else archive_root,
            target_mode=target_mode,
            confirm_replace=confirm,
            new_notebook_name=new_notebook,
        )
    except ValidationError as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return None, "", 1

    result.mutation_metrics = replace(result.mutation_metrics, added_count=len(documents))
    effective_notebook = result.target_notebook_name or args.notebook_name
    print(
        f"Consolidated {len(documents)} document(s) into "
        f"{len(result.consolidated_sources)} bundle(s)."
    )
    print(_ascii_safe(result.format_metrics_summary()))
    return result, effective_notebook, 0


def _audit_cli_documents(
    docs: list[SourceDocument],
    destination_id: str,
    state_dir: str | Path,
    *,
    auto_fix: bool = False,
) -> list[SourceDocument]:
    """Audit CLI input docs, optionally auto-fix, and raise on remaining blocking issues."""
    if not docs:
        return docs
    ledger_mod = importlib.import_module("notebookbridge.services.sync_ledger")
    audit_mod = importlib.import_module("notebookbridge.services.metadata_audit")
    ledger_svc = ledger_mod.SyncLedgerService(state_dir)
    audit_svc = audit_mod.MetadataAuditService()
    dest_slug = sanitize_notebook_slug(destination_id)
    report = audit_svc.audit(
        docs=docs,
        ledger=ledger_svc.load_ledger(),
        target_type="notebooklm",
        target_destination_id=dest_slug,
    )
    working_docs = list(docs)
    if not report.passed and auto_fix:
        working_docs = list(
            audit_svc.apply_audit_fixes(
                docs=working_docs,
                report=report,
                ledger_service=ledger_svc,
                fix_approved=True,
            )
        )
        report = audit_svc.audit(
            docs=working_docs,
            ledger=ledger_svc.load_ledger(),
            target_type="notebooklm",
            target_destination_id=dest_slug,
        )
    if report.blocking_count > 0:
        msg = (
            f"Metadata audit failed for '{destination_id}' with "
            f"{report.blocking_count} blocking error(s)."
        )
        raise MetadataAuditError(msg)
    return working_docs


def _auto_fix_cli_documents(
    docs: list[SourceDocument],
    destination_id: str,
    state_dir: str | Path,
) -> list[SourceDocument]:
    """Repair auto-fixable metadata issues on CLI input docs and enforce blocking gate."""
    return _audit_cli_documents(docs, destination_id, state_dir, auto_fix=True)


def _audit_consolidate_docs_if_needed(
    args: argparse.Namespace,
    documents: list[SourceDocument],
) -> tuple[list[SourceDocument], int]:
    """Run metadata audit/auto-fix on consolidate documents when requested or syncing."""
    if not documents:
        return documents, 0
    auto_fix = bool(getattr(args, "auto_fix_metadata", False))
    has_target_sync = bool(
        getattr(args, "compact", False)
        or getattr(args, "to_disk", False)
        or getattr(args, "to_obsidian", False)
        or getattr(args, "backup_dir", None)
    )
    if not (auto_fix or has_target_sync):
        return documents, 0
    try:
        cfg_safe = _get_config_store().load()
        st_dir: str | Path = cfg_safe.state_dir
    except (StateError, OSError):
        st_dir = "."
    try:
        audited = _audit_cli_documents(
            documents,
            args.notebook_name,
            st_dir,
            auto_fix=auto_fix,
        )
    except MetadataAuditError as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return [], 1
    return audited, 0


def _build_standard_consolidate_result(
    documents: list[SourceDocument],
    effective_notebook: str,
    max_words: int,
) -> CompactionResult:
    """Consolidate documents into bundles and build a CompactionResult summary."""
    consolidation_mod = importlib.import_module("notebookbridge.services.consolidation")
    compaction_mod = importlib.import_module("notebookbridge.services.notebook_compaction")
    service = consolidation_mod.ConsolidationService(default_max_words=max_words)
    bundles = service.consolidate(
        documents=documents,
        notebook_name=effective_notebook,
        max_words=max_words,
    )
    before_metrics = [SourceCapacityMetric.from_document(d, max_words) for d in documents]
    after_metrics = [SourceCapacityMetric.from_document(b, max_words) for b in bundles]
    orig_words = sum(m.word_count for m in before_metrics)
    comp_words = sum(m.word_count for m in after_metrics)
    savings = max(0, orig_words - comp_words)
    bundle_red = max(0, len(documents) - len(bundles))
    result = compaction_mod.CompactionResult(
        notebook_name=effective_notebook,
        original_word_count=orig_words,
        compacted_word_count=comp_words,
        word_count_savings=savings,
        original_source_count=len(documents),
        compacted_bundle_count=len(bundles),
        bundle_count_reduction=bundle_red,
        changes_needed=bool(savings or bundle_red),
        is_optimal=not bool(savings or bundle_red),
        consolidated_sources=bundles,
        before_source_metrics=before_metrics,
        after_bundle_metrics=after_metrics,
        mutation_metrics=MutationMetrics(added_count=len(documents)),
        target_notebook_name=effective_notebook,
    )
    print(f"Consolidated {len(documents)} document(s) into {len(bundles)} bundle(s).")
    print(_ascii_safe(result.format_metrics_summary()))
    return result


def handle_consolidate(args: argparse.Namespace) -> int:
    """Handle consolidate subcommand execution with optional chaining and compaction modes."""
    documents, input_err = _load_consolidate_inputs(args)
    if input_err != 0:
        return input_err

    documents, audit_err = _audit_consolidate_docs_if_needed(args, documents)
    if audit_err != 0:
        return audit_err

    replace_in_place = bool(getattr(args, "replace_in_place", False))
    confirm = bool(getattr(args, "confirm", False))
    if replace_in_place and not confirm:
        print(
            "[ERROR] Confirmation required (--confirm) to replace existing notebook in-place.",
            file=sys.stderr,
        )
        return 1

    raw_mode = (
        str(getattr(args, "ingestion_mode", "full_sync") or "full_sync")
        .strip()
        .lower()
        .replace("-", "_")
    )
    is_dry_run_mode = raw_mode == "dry_run"

    new_notebook = getattr(args, "new_notebook", None)
    exit_code = 0
    try:
        if bool(getattr(args, "compact", False)):
            result, effective_notebook, compact_err = _run_compact_consolidate_cli(
                args,
                documents,
                force_dry_run=is_dry_run_mode,
            )
            if compact_err != 0 or result is None:
                return compact_err
        else:
            effective_notebook = (new_notebook or "").strip() or args.notebook_name
            result = _build_standard_consolidate_result(
                documents, effective_notebook, args.max_words
            )

        if is_dry_run_mode:
            print(
                f"[OK] Dry run complete for notebook '{_ascii_safe(effective_notebook)}' "
                "(no files exported)."
            )
        else:
            _export_chained_targets(
                notebook_name=effective_notebook,
                bundles=result.consolidated_sources,
                options=_ChainedExportOptions(
                    to_disk=bool(getattr(args, "to_disk", False)),
                    to_obsidian=bool(getattr(args, "to_obsidian", False)),
                    backup_dir=getattr(args, "backup_dir", None),
                    workspace_dir=getattr(args, "workspace_dir", None),
                    vault_dir=getattr(args, "vault_dir", None),
                ),
            )
    except (ConsolidationError, ValidationError, OSError) as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        exit_code = 1

    return exit_code


def handle_sync_state(args: argparse.Namespace) -> int:
    """Handle sync-state subcommand execution."""
    json_state_mod = importlib.import_module("notebookbridge.adapters.json_state")
    repo = json_state_mod.JsonStateRepository(file_path=args.state_file)
    try:
        state = repo.load()
        if args.source_id:
            state.register_source(
                source_id=args.source_id,
                content_hash=args.content_hash or "a" * 64,
                notebooklm_id=args.notebooklm_id or f"nlm_{args.source_id}",
            )
            repo.save(state)
            print(f"Saved state entry for source_id={_ascii_safe(args.source_id)}")
        else:
            print(f"State loaded: {len(state.entries)} entries.")
    except (StateError, ValidationError, OSError, RecursionError) as exc:
        print(f"[ERROR] Failed to access state file: {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    return 0


def handle_bug_report(args: argparse.Namespace) -> int:
    """Handle bug-report subcommand execution."""
    error_msg = getattr(args, "error", None) or getattr(args, "message", None) or "Unexpected error"
    traceback_str = getattr(args, "traceback", None) or ""
    out_path = Path(args.out) if getattr(args, "out", None) else None

    if out_path is not None and out_path.exists() and out_path.is_dir():
        print(
            f"[ERROR] Output report path is a directory: {_ascii_safe(out_path)}",
            file=sys.stderr,
        )
        return 1

    if getattr(args, "output_zip", None):
        zip_path = Path(args.output_zip)
        if zip_path.exists() and zip_path.is_dir():
            print(
                f"[ERROR] Output zip path is a directory: {_ascii_safe(zip_path)}",
                file=sys.stderr,
            )
            return 1
        diag_mod = importlib.import_module("notebookbridge.utils.diagnostics")
        exporter = diag_mod.DiagnosticExporter()
        try:
            exporter.export_bundle(zip_path)
        except (OSError, ValidationError) as exc:
            print(
                f"[ERROR] Failed to export diagnostic bundle: {_ascii_safe(exc)}",
                file=sys.stderr,
            )
            return 1
        print(f"[OK] Exported diagnostic bundle to {_ascii_safe(zip_path)}")

    bug_mod = importlib.import_module("notebookbridge.cli.bug_reporter")
    try:
        markdown_body, github_url = bug_mod.create_bug_report(
            error_message=error_msg,
            traceback_str=traceback_str,
            output_path=out_path,
        )
    except (OSError, ValidationError) as exc:
        print(f"[ERROR] Failed to write bug report: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    print("Generated Bug Report:")
    print(_ascii_safe(markdown_body))
    print(f"\nGitHub Issue URL: {_ascii_safe(github_url)}")
    return 0


def handle_health(args: argparse.Namespace) -> int:
    """Handle health subcommand execution."""
    store = _get_config_store(config_path=getattr(args, "config_path", None))
    try:
        config = store.load()
        ws_dir = getattr(args, "workspace_dir", None) or config.workspace_dir
        st_dir = getattr(args, "state_dir", None) or config.state_dir
        dl_dir = getattr(args, "downloads_dir", None) or config.downloads_dir
    except (StateError, OSError, json.JSONDecodeError, KeyError):
        ws_dir = getattr(args, "workspace_dir", None)
        st_dir = getattr(args, "state_dir", None)
        dl_dir = getattr(args, "downloads_dir", None)

    user_data_dir = getattr(args, "user_data_dir", None)
    net_timeout = getattr(args, "network_timeout", 1.0)

    validation_mod = importlib.import_module("notebookbridge.services.validation")
    validator = validation_mod.PreflightValidator()
    run_health_fn = getattr(validator, "run_health_check", None)
    if callable(run_health_fn):
        try:
            report = run_health_fn(
                workspace_dir=ws_dir,
                state_dir=st_dir,
                downloads_dir=dl_dir,
                user_data_dir=user_data_dir,
                network_timeout=net_timeout,
            )
        except (ValidationError, OSError) as exc:
            print(f"[ERROR] Health check failed: {_ascii_safe(exc)}", file=sys.stderr)
            return 1
        if getattr(args, "json", False):
            data = {
                "passed": report.passed,
                "overall_status": report.overall_status,
                "timestamp": getattr(report, "timestamp", ""),
                "probes": [asdict(p) if dataclasses.is_dataclass(p) else p for p in report.probes],
            }
            print(json.dumps(data, indent=2, ensure_ascii=True))
        else:
            tag = "[OK]" if report.passed else "[FAIL]"
            print(f"{tag} System health: {_ascii_safe(report.overall_status)}")
            for probe in report.probes:
                print(
                    f"  - {_ascii_safe(probe.probe_id)}: [{_ascii_safe(probe.status)}] "
                    f"{_ascii_safe(probe.message)} ({probe.latency_ms:.1f}ms)"
                )
        return 0 if report.passed else 1

    # Compatibility fallback if Task 2.2 has not completed run_health_check yet
    try:
        result = validator.check_environment_health(path=ws_dir or ".")
    except (ValidationError, OSError) as exc:
        print(f"[ERROR] Health check failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        data = {
            "passed": result.is_valid,
            "overall_status": "PASS" if result.is_valid else "FAIL",
            "metrics": result.metrics,
            "errors": result.errors,
        }
        print(json.dumps(data, indent=2, ensure_ascii=True))
    else:
        tag = "[OK]" if result.is_valid else "[FAIL]"
        print(f"{tag} System health: {'PASS' if result.is_valid else 'FAIL'}")
    return 0 if result.is_valid else 1


def _ascii_safe(value: object) -> str:
    """Return an ASCII-safe representation for Windows cp1252 stdout/stderr parity."""
    return str(value).encode("ascii", errors="backslashreplace").decode("ascii")


def _handle_library_list(
    args: argparse.Namespace,
    ws_dir: Path,
    lib_service: SourceLibraryService,
    ledger_service: SyncLedgerService,
) -> int:
    """Handle library list subcommand."""
    try:
        ledger = ledger_service.load_ledger()
    except (StateError, OSError) as exc:
        print(f"[ERROR] Failed to read sync ledger: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    try:
        entries = lib_service.index_workspace(workspace_dir=ws_dir, ledger=ledger)
    except (ValidationError, OSError) as exc:
        print(f"[ERROR] Failed to index workspace: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    src_lib_mod = importlib.import_module("notebookbridge.services.source_library")
    criteria = src_lib_mod.SourceFilterCriteria(
        query=getattr(args, "query", "") or "",
        location_prefix=getattr(args, "location", "") or "",
        content_type=getattr(args, "type", "") or "",
        linked_notebook=getattr(args, "notebook", "") or "",
    )
    filtered = lib_service.filter_and_sort(entries, criteria)
    if getattr(args, "json", False):
        out_list = [
            {
                "source_id": e.source_id,
                "title": e.title,
                "path": str(e.path),
                "original_content_type": e.original_content_type,
                "word_count": e.word_count,
                "original_timestamp": e.original_timestamp,
                "processed_timestamp": e.processed_timestamp,
                "linked_notebooks": list(e.linked_notebooks),
            }
            for e in filtered
        ]
        print(json.dumps(out_list, indent=2, ensure_ascii=True))
    else:
        print(f"[OK] Found {len(filtered)} matching source(s):")
        for e in filtered:
            linked_str = ", ".join(e.linked_notebooks) if e.linked_notebooks else "none"
            print(
                f"  - {_ascii_safe(e.source_id)}: {_ascii_safe(e.title)} "
                f"({_ascii_safe(e.original_content_type)}, {e.word_count} words) "
                f"[Notebooks: {_ascii_safe(linked_str)}]"
            )
    return 0


def _handle_library_prune(
    args: argparse.Namespace,
    ws_dir: Path,
    coordinator: NotebookSyncCoordinator,
) -> int:
    """Handle library prune subcommand."""
    target_type = getattr(args, "target_type", "notebooklm")
    try:
        provider = _build_target_provider_lazy(target_type)
    except (ValidationError, OSError) as exc:
        print(
            f"[ERROR] Target provider '{_ascii_safe(target_type)}' unavailable: {_ascii_safe(exc)}",
            file=sys.stderr,
        )
        return 1
    try:
        res = coordinator.remove_sources_from_notebook(
            notebook_slug=args.notebook,
            source_ids=args.source_id,
            workspace_dir=ws_dir,
            target_provider=provider,
            target_type=target_type,
            delete_full_bundle=getattr(args, "delete_full_bundle", False),
            allow_quota_swap=getattr(args, "allow_quota_swap", False),
        )
    except (ValidationError, StateError, OSError) as exc:
        print(f"[ERROR] Prune failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    else:
        print(
            f"[OK] Pruned {len(args.source_id)} source(s) from notebook "
            f"'{_ascii_safe(args.notebook)}' (deleted remote: {len(res.deleted_remote_ids)})"
        )
        return 0


def _handle_library_delete(
    args: argparse.Namespace,
    ws_dir: Path,
    coordinator: NotebookSyncCoordinator,
) -> int:
    """Handle library delete subcommand."""
    target_type = getattr(args, "target_type", "notebooklm")
    paths: list[Path] = []
    for sid in args.source_id:
        p = Path(sid)
        if p.is_file():
            paths.append(p)
        elif (ws_dir / sid).exists():
            paths.append(ws_dir / sid)
        elif (ws_dir / f"{sid}.md").exists():
            paths.append(ws_dir / f"{sid}.md")
        else:
            paths.append(ws_dir / f"{sid}.md")
    remove_remote = getattr(args, "remove_remote", False)
    target_provider = None
    if remove_remote:
        try:
            target_provider = _build_target_provider_lazy(target_type)
        except (ValidationError, OSError) as exc:
            print(
                f"[ERROR] Remote target provider '{_ascii_safe(target_type)}' unavailable: "
                f"{_ascii_safe(exc)}",
                file=sys.stderr,
            )
            return 1
    try:
        del_res = coordinator.delete_local_sources(
            paths=paths,
            workspace_dir=ws_dir,
            remove_remote=remove_remote,
            target_provider=target_provider,
        )
    except (ValidationError, StateError, OSError) as exc:
        print(f"[ERROR] Delete failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    else:
        print(
            f"[OK] Deleted {len(del_res.deleted_paths)} local source file(s) and "
            f"tombstoned {len(del_res.tombstoned_blobs)} CAS blob(s)."
        )
        return 0


def _handle_library_reconcile(
    args: argparse.Namespace,
    ws_dir: Path,
    coordinator: NotebookSyncCoordinator,
) -> int:
    """Handle library reconcile subcommand."""
    target_type = getattr(args, "target_type", "notebooklm")
    try:
        reconcile_provider = _build_target_provider_lazy(target_type)
    except (ValidationError, OSError):
        reconcile_provider = None
    try:
        remaining = coordinator.reconcile_pending_deletes(
            workspace_dir=ws_dir,
            target_provider=reconcile_provider,
        )
    except (ValidationError, StateError, OSError) as exc:
        print(f"[ERROR] Reconcile failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    else:
        print(f"[OK] Reconciled pending deletions. Remaining pending: {remaining}")
        return 0


def handle_library(args: argparse.Namespace) -> int:
    """Handle library subcommands (list, prune, delete, reconcile)."""
    subcmd = getattr(args, "library_command", None)
    if not subcmd:
        print("[ERROR] Subcommand required: list, prune, delete, reconcile", file=sys.stderr)
        return 1

    store = _get_config_store(config_path=getattr(args, "config_path", None))
    try:
        cfg = store.load()
        default_ws = cfg.workspace_dir
        default_st = cfg.state_dir
    except (StateError, OSError, json.JSONDecodeError, KeyError):
        default_ws = "."
        default_st = "."

    ws_dir = Path(getattr(args, "workspace_dir", None) or default_ws).resolve()
    st_dir = Path(getattr(args, "state_dir", None) or default_st).resolve()

    src_lib_mod = importlib.import_module("notebookbridge.services.source_library")
    ledger_mod = importlib.import_module("notebookbridge.services.sync_ledger")
    lib_service = src_lib_mod.SourceLibraryService()
    ledger_service = ledger_mod.SyncLedgerService(st_dir)

    if subcmd == "list":
        return _handle_library_list(args, ws_dir, lib_service, ledger_service)

    coord_mod = importlib.import_module("notebookbridge.services.notebook_sync_coordinator")
    coordinator = coord_mod.NotebookSyncCoordinator(lib_service, ledger_service)
    if subcmd == "prune":
        return _handle_library_prune(args, ws_dir, coordinator)
    if subcmd == "delete":
        return _handle_library_delete(args, ws_dir, coordinator)
    if subcmd == "reconcile":
        return _handle_library_reconcile(args, ws_dir, coordinator)

    print(f"[ERROR] Unknown library subcommand '{_ascii_safe(subcmd)}'", file=sys.stderr)
    return 1


def handle_extract_notebook(args: argparse.Namespace) -> int:
    """Handle extract-notebook subcommand execution."""
    compaction_mod = importlib.import_module("notebookbridge.services.notebook_compaction")
    exporter = compaction_mod.LocalNotebookExporter()
    try:
        written_files = exporter.extract_notebook_sources(
            notebook_name_or_id=args.notebook,
            output_dir=args.output_dir,
            compact=args.compact,
            max_words=args.max_words,
        )
    except (ValidationError, OSError) as exc:
        print(f"Extraction failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    else:
        print(
            f"Successfully extracted {len(written_files)} source document(s) to "
            f"{_ascii_safe(args.output_dir)}."
        )
        return 0


_MAX_TCP_PORT = 65535


def handle_gui(args: argparse.Namespace) -> int:
    """Handle gui subcommand execution by launching the universal GUI."""
    universal_app = importlib.import_module("notebookbridge.gui.universal_app")
    if bool(getattr(args, "smoke_check", False)):
        icon_count = len(universal_app.VIEW_ICONS)
        smoke_app = universal_app.NotebookBridgeUniversalApp(form_factor="DESKTOP", headless=True)
        smoke_app._shutdown_session()  # noqa: SLF001
        print(f"GUI smoke check passed (icons={icon_count}).")
        return 0

    is_desktop = not getattr(args, "mobile", False)
    is_web = bool(getattr(args, "web", False))
    host = str(getattr(args, "host", "127.0.0.1"))
    port = int(getattr(args, "port", 8550))
    if not (1 <= port <= _MAX_TCP_PORT):
        print(
            f"[ERROR] Invalid port '{port}': must be between 1 and {_MAX_TCP_PORT}.",
            file=sys.stderr,
        )
        return 1
    open_browser = not bool(getattr(args, "no_browser", False))
    desktop_smoke_timeout = getattr(args, "desktop_smoke_timeout", None)
    kwargs: dict[str, Any] = {
        "desktop": is_desktop,
        "web": is_web,
        "host": host,
        "port": port,
        "open_browser": open_browser,
    }
    if desktop_smoke_timeout is not None:
        timeout_val = float(desktop_smoke_timeout)
        if not math.isfinite(timeout_val) or timeout_val <= 0:
            print(
                "[ERROR] Invalid desktop smoke timeout: must be a positive finite number.",
                file=sys.stderr,
            )
            return 1
        kwargs["desktop_smoke_timeout"] = timeout_val
    universal_app.run_universal_app(**kwargs)
    return 0


def _format_browser_url(host: str, port: int) -> str:
    """Format an HTTP browser launch URL, bracketing IPv6 literals and mapping unspecified addrs."""
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return f"http://{host}:{port}"
    if addr.is_unspecified:
        browser_host = "127.0.0.1" if addr.version == 4 else "[::1]"  # noqa: PLR2004
    elif addr.version == 6:  # noqa: PLR2004
        browser_host = f"[{addr}]"
    else:
        browser_host = str(addr)
    return f"http://{browser_host}:{port}"


def handle_web_dashboard(args: argparse.Namespace) -> int:
    """Handle web-dashboard subcommand execution by serving the FastAPI WebDashboard."""
    web_dashboard = importlib.import_module("notebookbridge.gui.web_dashboard")
    host = str(getattr(args, "host", "127.0.0.1"))
    port = int(getattr(args, "port", 8000))
    if not (1 <= port <= _MAX_TCP_PORT):
        print(
            f"[ERROR] Invalid port '{port}': must be between 1 and {_MAX_TCP_PORT}.",
            file=sys.stderr,
        )
        return 1
    timer: threading.Timer | None = None
    if not getattr(args, "no_browser", False):
        url = _format_browser_url(host, port)
        timer = threading.Timer(0.3, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()
    try:
        web_dashboard.serve_web_dashboard(host=host, port=port)
    finally:
        if timer is not None:
            timer.cancel()
    return 0


def handle_auth(args: argparse.Namespace) -> int:
    """Handle auth subcommand execution for NotebookLM browser authentication."""
    timeout = float(args.timeout)
    if not math.isfinite(timeout) or timeout <= 0:
        print(
            "[ERROR] Invalid timeout: must be a positive finite number.",
            file=sys.stderr,
        )
        return 1
    gateway_module = importlib.import_module("notebookbridge.adapters.playwright_gateway")
    gateway = gateway_module.PlaywrightNotebookLMGateway(
        user_data_dir=args.user_data_dir,
        headless=bool(args.headless),
    )
    try:
        gateway.authenticate(timeout_ms=int(timeout * 1000))
    except DomainError as exc:
        print(f"Authentication failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    finally:
        gateway.close()
    resolved_dir = getattr(gateway, "user_data_dir", args.user_data_dir)
    print(f"Authenticated NotebookLM session in {_ascii_safe(resolved_dir)}")
    return 0


def _run_watch_poll(
    service: WatchlistMonitorService,
    args: argparse.Namespace,
    webhook_hub: WebhookRelayHub | None,
) -> None:
    result = service.run_cycle(force=True)
    print(
        f"Watchlist cycle completed: checked={result.checked_count}, "
        f"changed={len(result.changed_outcomes)}, "
        f"unchanged={len(result.unchanged_entry_ids)}, "
        f"errors={len(result.error_entry_ids)}"
    )
    if args.summarize and result.changed_outcomes:
        summaries = (
            list(result.summary_artifacts)
            if result.summary_artifacts
            else service.summarize_and_notify(
                result.changed_outcomes,
                notebook_name=args.notebook,
                archive_dir=args.archive_dir,
                webhook_hub=webhook_hub,
            )
        )
        print(f"Generated {len(summaries)} What's New change summary artifact(s).")
        for s in summaries:
            print(f"  - [{_ascii_safe(s.summary_id)}] Saved to: {_ascii_safe(s.archive_path)}")


def _handle_watch_schedule_ops(args: argparse.Namespace) -> int | None:
    if not (
        getattr(args, "install_schedule", False)
        or getattr(args, "uninstall_schedule", False)
        or getattr(args, "schedule_status", False)
    ):
        return None

    sched_mod = importlib.import_module("notebookbridge.adapters.os_scheduler")
    guard_mod = importlib.import_module("notebookbridge.services.subprocess_guard")
    try:
        if getattr(args, "install_schedule", False):
            adapter = sched_mod.OSSchedulerAdapter()
            freq = sched_mod.ScheduleFrequency(args.schedule_frequency)
            status = adapter.install_schedule(frequency=freq, notebook=args.notebook)
            print(
                f"Installed OS schedule (backend: {status.backend}, frequency: {status.frequency})."
            )
            if status.warning:
                print(f"Warning: {_ascii_safe(status.warning)}")
            return 0

        if getattr(args, "uninstall_schedule", False):
            adapter = sched_mod.OSSchedulerAdapter()
            status = adapter.uninstall_schedule()
            print(f"Uninstalled OS schedule (backend: {status.backend}).")
            return 0

        if getattr(args, "schedule_status", False):
            adapter = sched_mod.OSSchedulerAdapter()
            status = adapter.get_status()
            if status.installed:
                print(
                    f"OS schedule is active (backend: {status.backend}, "
                    f"frequency: {status.frequency}, command: {_ascii_safe(status.command)})."
                )
            else:
                print(f"OS schedule is not installed (backend: {status.backend}).")
            if status.warning:
                print(f"Warning: {_ascii_safe(status.warning)}")
            return 0
    except (guard_mod.SubprocessGuardError, OSError, ValueError) as exc:
        print(f"Schedule operation failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    return None


def handle_watch(args: argparse.Namespace) -> int:  # noqa: C901, PLR0912
    """Handle watch subcommand for watchlist monitoring, polling, and change summarization."""
    schedule_code = _handle_watch_schedule_ops(args)
    if schedule_code is not None:
        return schedule_code

    try:
        watchlist_file = Path(args.watchlist_file)
        wl_store_mod = importlib.import_module("notebookbridge.adapters.watchlist_store")
        repo = wl_store_mod.AtomicWatchlistRepository(file_path=watchlist_file)

        webhook_hub: WebhookRelayHub | None = None
        if args.webhook_url:
            webhook_mod = importlib.import_module("notebookbridge.adapters.webhook_relay")
            webhook_hub = webhook_mod.WebhookRelayHub(
                endpoints=[args.webhook_url],
                secret=args.webhook_secret or "default_secret",
            )

        wl_mon_mod = importlib.import_module("notebookbridge.services.watchlist_monitor")
        service = wl_mon_mod.WatchlistMonitorService(
            repository=repo,
            archive_dir=args.archive_dir if args.summarize else None,
            webhook_hub=webhook_hub,
        )

        if args.add:
            title = args.title or args.add
            entry = service.register_entry(
                target_uri=args.add,
                title=title,
                source_kind=WatchlistSourceKind(args.kind),
                interval_seconds=args.interval,
                notebook_name=args.notebook,
            )
            print(
                f"Registered watchlist entry: id={_ascii_safe(entry.entry_id)} "
                f"uri={_ascii_safe(entry.target_uri)}"
            )

        if args.remove:
            if not service.remove_entry(args.remove):
                print(f"Watchlist entry '{_ascii_safe(args.remove)}' not found.", file=sys.stderr)
                return 1
            print(f"Removed watchlist entry: {_ascii_safe(args.remove)}")

        if args.list:
            entries = service.list_entries()
            if not entries:
                print("No watchlist entries configured.")
            else:
                print(f"Watchlist contains {len(entries)} entry/entries:")
                for e in entries:
                    print(
                        f"- [{_ascii_safe(e.entry_id)}] {_ascii_safe(e.title)} "
                        f"({e.source_kind.value}) -> {_ascii_safe(e.target_uri)} "
                        f"(interval: {e.interval_seconds}s)"
                    )

        if args.run_once:
            _run_watch_poll(service, args, webhook_hub)

        if not (args.add or args.remove or args.list or args.run_once):
            entries = service.list_entries()
            print(f"Watchlist loaded: {len(entries)} entries. Use --help to view options.")
    except (
        ValidationError,
        StateError,
        DomainError,
        KeyError,
        ValueError,
        OSError,
        RecursionError,
    ) as exc:
        print(f"Watchlist operation failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    else:
        return 0


_SENSITIVE_CONFIG_KEY_TOKENS = (
    "primary_email",
    "secret",
    "password",
    "passwd",
    "passphrase",
    "api_key",
    "apikey",
    "token",
    "private_key",
    "credential",
    "cookie",
)


def _redact_config_value(value: Any) -> Any:  # noqa: ANN401
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k, v in value.items():
            lowered = str(k).lower()
            if any(tok in lowered for tok in _SENSITIVE_CONFIG_KEY_TOKENS) and v:
                result[k] = "[REDACTED]"
            else:
                result[k] = _redact_config_value(v)
        return result
    if isinstance(value, list):
        return [_redact_config_value(item) for item in value]
    return value


def _format_safe_config_json(config_dict: dict[str, Any]) -> str:
    """Format config.json dictionary safely with sensitive PII/secret fields masked as ASCII."""
    safe = _redact_config_value(config_dict)
    return json.dumps(safe, indent=2, ensure_ascii=True)


def _apply_setup_updates(config: Any, args: argparse.Namespace) -> tuple[bool, int]:  # noqa: ANN401
    """Validate and apply directory, profile, target, and zero-PII flags onto AppConfig."""
    mutated = False
    for attr, label in (
        ("workspace_dir", "--workspace-dir"),
        ("state_dir", "--state-dir"),
        ("downloads_dir", "--downloads-dir"),
    ):
        val = getattr(args, attr, None)
        if val is not None:
            resolved = _validate_writable_dir(str(val))
            if resolved is None:
                print(
                    f"[ERROR] Directory for {label} is not writable: {_ascii_safe(val)}",
                    file=sys.stderr,
                )
                return False, 1
            setattr(config, attr, str(resolved))
            mutated = True

    profile_name = getattr(args, "profile_name", None)
    if profile_name is not None:
        config.profile_name = str(profile_name).strip()
        mutated = True

    if bool(getattr(args, "zero_pii", False)):
        config.primary_email = ""
        for attr in ("workspace_dir", "state_dir", "downloads_dir"):
            resolved = _validate_writable_dir(str(getattr(config, attr)))
            if resolved is None:
                print(
                    f"[ERROR] Required setup directory '{attr}' is not writable: "
                    f"{_ascii_safe(getattr(config, attr))}",
                    file=sys.stderr,
                )
                return False, 1
            setattr(config, attr, str(resolved))
        mutated = True

    return mutated, 0


def handle_setup(args: argparse.Namespace) -> int:
    """Handle setup subcommand for zero-PII config.json initialization, update, and reset."""
    store = _get_config_store(config_path=getattr(args, "config_path", None))

    if bool(getattr(args, "reset", False)):
        try:
            reset_cfg = store.reset_non_destructive()
        except (StateError, OSError) as exc:
            print(
                f"[ERROR] Failed to reset setup configuration: {_ascii_safe(exc)}",
                file=sys.stderr,
            )
            return 1
        print(
            "[OK] Reset config.json non-destructively "
            f"(state.json and notebooks/ preserved): {_ascii_safe(store.config_path)}"
        )
        if bool(getattr(args, "show", False)):
            print(_format_safe_config_json(reset_cfg.to_dict()))
        return 0

    try:
        config = store.load()
    except (StateError, OSError) as exc:
        print(f"[ERROR] Failed to load config.json: {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    mutated, err_code = _apply_setup_updates(config, args)
    if err_code != 0:
        return err_code

    if mutated:
        try:
            saved_path = store.save(config)
        except (StateError, OSError) as exc:
            print(f"[ERROR] Failed to save config.json: {_ascii_safe(exc)}", file=sys.stderr)
            return 1
        print(f"[OK] Saved setup configuration to {_ascii_safe(saved_path)}")

    if bool(getattr(args, "show", False)) or not mutated:
        print(_format_safe_config_json(config.to_dict()))

    return 0


def _merge_recommendations(
    recs: list[Any],
    discovered: list[Any],
    max_results: int,
) -> list[dict[str, Any]]:
    """Deduplicate and merge recommender + discovery candidate items up to max_results."""
    merged: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in [*recs, *discovered]:
        if item.url and item.url not in seen_urls:
            seen_urls.add(item.url)
            merged.append(
                {
                    "url": item.url,
                    "title": item.title,
                    "snippet": item.snippet,
                    "relevance_score": item.relevance_score,
                    "auto_approved": item.auto_approved,
                    "source": item.source,
                }
            )
    return merged[:max_results]


def handle_recommend(args: argparse.Namespace) -> int:
    """Handle recommend subcommand combining ResourceRecommendationEngine and web discovery."""
    topic = str(getattr(args, "topic", "") or "").strip()
    source_file = getattr(args, "source_file", None)
    seed_urls: list[str] = list(getattr(args, "seed_url", None) or [])
    max_results = max(1, int(getattr(args, "max_results", 10)))
    as_json = bool(getattr(args, "as_json", False))

    documents: list[SourceDocument] = []
    if source_file:
        src_path = Path(source_file)
        if not src_path.is_file():
            print(f"[ERROR] Source file not found: {_ascii_safe(source_file)}", file=sys.stderr)
            return 1
        try:
            documents, _ = _load_documents_from_file(src_path)
        except ValidationError as exc:
            print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
            return 1

    if not topic and not documents and not seed_urls:
        print(
            "[ERROR] Provide at least one of --topic, --source-file, or --seed-url.",
            file=sys.stderr,
        )
        return 1

    rec_mod = importlib.import_module("notebookbridge.services.resource_recommender")
    recs = rec_mod.ResourceRecommendationEngine().recommend_resources(
        target_notebook={"name": topic or "CLI Context", "sources": documents},
        user_description=topic,
        max_results=max_results,
    )
    discovery_docs = documents or [
        SourceDocument(id="topic", title=topic or "topic", content=topic or "topic")
    ]
    disc_mod = importlib.import_module("notebookbridge.services.web_discovery")
    discovered = disc_mod.WebResourceDiscoveryService().discover_candidates(
        documents=discovery_docs,
        external_urls=seed_urls or None,
        min_relevance=0.0 if seed_urls else 0.60,
    )
    merged = _merge_recommendations(recs, discovered, max_results)

    if as_json:
        print(json.dumps(merged, indent=2, ensure_ascii=True))
    else:
        print(f"[OK] Found {len(merged)} recommended resource(s):")
        for item in merged:
            safe_title = str(item["title"]).encode("ascii", errors="replace").decode("ascii")
            safe_url = str(item["url"]).encode("ascii", errors="replace").decode("ascii")
            safe_source = str(item["source"]).encode("ascii", errors="replace").decode("ascii")
            print(f"  - [{item['relevance_score']:.2f}] {safe_title} -> {safe_url} ({safe_source})")
    return 0


def _load_merge_sources(sources: list[str]) -> tuple[list[dict[str, Any]], int]:
    """Validate and load all merge source directories/files into notebook payload dicts."""
    payloads: list[dict[str, Any]] = []
    for raw_src in sources:
        src_path = Path(raw_src)
        if not src_path.exists():
            print(f"[ERROR] Merge source not found: {_ascii_safe(raw_src)}", file=sys.stderr)
            return [], 1
        try:
            payloads.append(_load_notebook_payload(src_path))
        except (ValidationError, OSError) as exc:
            print(
                f"[ERROR] Failed to read merge source '{_ascii_safe(raw_src)}': {_ascii_safe(exc)}",
                file=sys.stderr,
            )
            return [], 1
    return payloads, 0


def _collect_existing_notebook_titles(
    ws_root: str | Path, dest_dir: Path, dest_name: str
) -> list[str]:
    """Collect existing notebook directory titles under ws_root/notebooks for collision checks."""
    existing_titles: list[str] = []
    notebooks_root = Path(ws_root).resolve() / "notebooks"
    if notebooks_root.is_dir():
        existing_titles.extend(p.name for p in notebooks_root.iterdir() if p.is_dir())
    if dest_dir.exists() and dest_name not in existing_titles:
        existing_titles.append(dest_name)
    return existing_titles


def handle_merge(args: argparse.Namespace) -> int:  # noqa: C901
    """Handle merge subcommand across 2+ source notebooks with collision and isolation guards."""
    sources: list[str] = list(getattr(args, "source", None) or [])
    min_merge_sources = 2
    if len(sources) < min_merge_sources:
        print("[ERROR] At least 2 --source inputs are required for merge.", file=sys.stderr)
        return 1

    dest_name = str(args.dest).strip()
    cfg, cfg_err = _load_config_safe()
    if cfg_err != 0 or cfg is None:
        return cfg_err
    ws_root = getattr(args, "workspace_dir", None) or cfg.workspace_dir
    vault_root = getattr(args, "vault_dir", None)

    try:
        dest_dir = resolve_notebook_dir(ws_root, dest_name)
    except ValidationError as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    source_payloads, err_code = _load_merge_sources(sources)
    if err_code != 0:
        return err_code

    all_merge_docs = [doc for payload in source_payloads for doc in payload.get("documents", [])]
    existing_titles = _collect_existing_notebook_titles(ws_root, dest_dir, dest_name)
    try:
        auto_fix = bool(getattr(args, "auto_fix_metadata", False))
        has_target_sync = bool(
            not args.dry_run
            or getattr(args, "to_disk", False)
            or getattr(args, "to_obsidian", False)
        )
        if all_merge_docs and (auto_fix or has_target_sync):
            st_dir = getattr(cfg, "state_dir", ".")
            audited_docs = _audit_cli_documents(
                all_merge_docs,
                dest_name,
                st_dir,
                auto_fix=auto_fix,
            )
            offset = 0
            for payload in source_payloads:
                count = len(payload.get("documents", []))
                if count:
                    payload["documents"] = audited_docs[offset : offset + count]
                    offset += count

        multi_mod = importlib.import_module("notebookbridge.services.notebook_consolidation")
        result = multi_mod.MultiNotebookConsolidationEngine().consolidate_multi_notebooks(
            source_notebooks=source_payloads,
            target_notebook_name=dest_name,
            dry_run=bool(args.dry_run),
            allow_overwrite=bool(args.allow_overwrite),
            existing_destination_titles=existing_titles,
        )
        print(
            f"[OK] Merged {len(sources)} notebook(s) into '{_ascii_safe(dest_name)}': "
            f"{len(result.original_documents)} source(s) -> {len(result.bundles)} bundle(s) "
            f"(saved {result.word_count_savings} words, dry_run={result.dry_run})."
        )
        for warning in result.unextractable_warnings:
            print(f"[WARN] {_ascii_safe(warning)}")

        if not args.dry_run:
            _export_chained_targets(
                notebook_name=dest_name,
                bundles=result.bundles,
                options=_ChainedExportOptions(
                    to_disk=bool(args.to_disk),
                    to_obsidian=bool(args.to_obsidian),
                    workspace_dir=ws_root,
                    vault_dir=vault_root,
                ),
            )
    except (ConsolidationError, ValidationError, MetadataAuditError, OSError) as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    return 0


def _collect_backup_documents(
    source_dir: str | None,
    source_file: str | None,
) -> list[SourceDocument]:
    """Collect backup documents from source_dir and/or source_file, raising ValidationError."""
    documents: list[SourceDocument] = []
    if source_dir:
        dir_path = Path(source_dir)
        if not dir_path.is_dir():
            msg = f"Source directory not found: {source_dir}"
            raise ValidationError(msg)
        documents.extend(_load_notebook_payload(dir_path)["documents"])

    if source_file:
        file_path = Path(source_file)
        if not file_path.is_file():
            msg = f"Source file not found: {source_file}"
            raise ValidationError(msg)
        file_docs, _ = _load_documents_from_file(file_path)
        documents.extend(file_docs)
    return documents


def _load_backup_documents(
    source_dir: str | None,
    source_file: str | None,
) -> tuple[list[SourceDocument], int]:
    """Validate and load backup input documents from source_dir and/or source_file."""
    if not source_dir and not source_file:
        print(
            "[ERROR] Provide at least one of --source-dir or --source-file for backup.",
            file=sys.stderr,
        )
        return [], 1

    try:
        documents = _collect_backup_documents(source_dir, source_file)
    except (ValidationError, OSError) as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return [], 1

    if not documents:
        print("[ERROR] No source documents found to back up.", file=sys.stderr)
        return [], 1

    return documents, 0


def handle_backup(args: argparse.Namespace) -> int:
    """Handle backup subcommand enforcing notebooks/<notebook_slug>/ isolation."""
    notebook_name = str(args.notebook).strip()
    documents, err_code = _load_backup_documents(
        getattr(args, "source_dir", None),
        getattr(args, "source_file", None),
    )
    if err_code != 0:
        return err_code

    cfg, cfg_err = _load_config_safe()
    if cfg_err != 0 or cfg is None:
        return cfg_err
    backup_root = getattr(args, "backup_dir", None) or cfg.cloud_backup_dir or cfg.workspace_dir

    try:
        target_dir = resolve_notebook_dir(backup_root, notebook_name)
        compaction_mod = importlib.import_module("notebookbridge.services.notebook_compaction")
        written = compaction_mod.LocalNotebookExporter().extract_notebook_sources(
            notebook_name_or_id=notebook_name,
            output_dir=backup_root,
            compact=False,
            sources=documents,
            isolate_notebook_dir=True,
        )
        print(
            f"[OK] Backed up {len(written)} document(s) for notebook "
            f"'{_ascii_safe(notebook_name)}' to {_ascii_safe(target_dir)}"
        )

        if bool(getattr(args, "to_obsidian", False)):
            vault_root = (
                getattr(args, "vault_dir", None)
                or cfg.obsidian_vault_dir
                or str(Path(backup_root) / "obsidian_vault")
            )
            slug = sanitize_notebook_slug(notebook_name)
            obsidian_mod = importlib.import_module("notebookbridge.extractors.obsidian")
            obs_files = obsidian_mod.ObsidianExporter().export_vault(
                list(documents),
                vault_dir=vault_root,
                notebook_name=notebook_name,
            )
            print(
                f"[OK] Exported {len(obs_files)} Obsidian note(s) to "
                f"{_ascii_safe(Path(vault_root) / slug)}"
            )
    except (ValidationError, OSError) as exc:
        print(f"[ERROR] {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    return 0


def _resolve_pull_conflict_policy(raw_policy: str) -> PullConflictPolicy:
    """Map CLI --conflict-policy argument to PullConflictPolicy."""
    pull_mod = importlib.import_module("notebookbridge.services.target_pull")
    normalized = raw_policy.strip().lower()
    if normalized == "overwrite":
        return pull_mod.PullConflictPolicy.OVERWRITE_LOCAL
    return pull_mod.PullConflictPolicy(normalized)


def _emit_cli_error(cause: str, next_step: str) -> None:
    """Emit standardized [ERROR] / [NEXT STEP] guidance to stderr."""
    print(f"[ERROR] {_ascii_safe(cause)}\n[NEXT STEP] {_ascii_safe(next_step)}", file=sys.stderr)


def _prompt_jit_notebooklm_auth(user_data_dir: Path | str) -> bool:
    """Prompt for JIT NotebookLM sign-in in TTY mode, or fail fast in non-TTY mode."""
    if not sys.stdin.isatty():
        _emit_cli_error(
            "Google NotebookLM session not authenticated.",
            "Run 'notebookbridge auth' to sign in.",
        )
        return False

    try:
        answer = (
            input("Google NotebookLM session not authenticated. Sign in now? [y/N]: ")
            .strip()
            .lower()
        )
    except EOFError:
        _emit_cli_error(
            "Google NotebookLM session not authenticated (stdin EOF).",
            "Run 'notebookbridge auth' to sign in.",
        )
        return False
    if answer not in ("y", "yes"):
        _emit_cli_error(
            "Google NotebookLM session not authenticated.",
            "Run 'notebookbridge auth' to sign in.",
        )
        return False

    auth_mod = importlib.import_module("notebookbridge.services.auth_sessions")
    exceptions_mod = importlib.import_module("notebookbridge.domain.exceptions")
    mgr = auth_mod.AuthSessionManager(base_dir=Path(user_data_dir).parent)
    try:
        status = mgr.authenticate_browser_provider(auth_mod.ProviderKind.NOTEBOOKLM)
    except exceptions_mod.BrowserRuntimeMissingError as exc:
        _emit_cli_error(
            str(exc),
            "Install Microsoft Edge, Google Chrome, or run 'playwright install chromium'.",
        )
        return False

    if not status.is_connected:
        _emit_cli_error(status.message, "Run 'notebookbridge auth' to sign in.")
        return False
    return True


def _resolve_pull_workspace_and_state(
    args: argparse.Namespace,
) -> tuple[Path, Path, Any]:
    """Resolve workspace_dir, state_dir, and loaded AppConfig for pull."""
    store = _get_config_store(config_path=getattr(args, "config_path", None))
    try:
        cfg = store.load()
        default_ws = cfg.workspace_dir
        default_st = cfg.state_dir
    except (StateError, OSError, json.JSONDecodeError, KeyError):
        cfg = None
        default_ws = "."
        default_st = "."

    ws_dir = Path(getattr(args, "workspace_dir", None) or default_ws).resolve()
    st_dir = Path(getattr(args, "state_dir", None) or default_st).resolve()
    return ws_dir, st_dir, cfg


def _prepare_pull_gateway(
    args: argparse.Namespace,
    normalized_target: str,
) -> tuple[Any, type[BaseException], int]:
    """Initialize NotebookLM gateway and verify/prompt auth when targeting notebooklm."""
    if normalized_target != "notebooklm":
        return None, OSError, 0
    gateway_module = importlib.import_module("notebookbridge.adapters.playwright_gateway")
    gateway = gateway_module.PlaywrightNotebookLMGateway(
        user_data_dir=getattr(args, "user_data_dir", "~/.config/notebooklm/playwright"),
        headless=True,
    )
    if not gateway.has_saved_session() and not _prompt_jit_notebooklm_auth(gateway.user_data_dir):
        gateway.close()
        return None, OSError, 1
    pw_sync_mod = importlib.import_module("playwright.sync_api")
    pw_error = getattr(pw_sync_mod, "Error", OSError)
    return gateway, pw_error, 0


def _emit_pull_preview(preview: Any, *, as_json: bool) -> None:  # noqa: ANN401
    if as_json:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "target": preview.target_type,
                    "source": preview.destination_id,
                    "pulled": len(preview.pulled_documents),
                    "new": len(preview.new_documents),
                    "identical": len(preview.identical_source_ids),
                    "fast_forward": len(preview.fast_forward_documents),
                    "local_ahead": [c.source_id for c in preview.local_ahead_items],
                    "conflicts": [c.source_id for c in preview.conflicts],
                    "warnings": preview.warnings,
                },
                indent=2,
                ensure_ascii=True,
            )
        )
        return
    print(
        f"[OK] Pull preview for {_ascii_safe(preview.target_type)}:"
        f"{_ascii_safe(preview.destination_id)} "
        f"(new={len(preview.new_documents)}, "
        f"identical={len(preview.identical_source_ids)}, "
        f"fast_forward={len(preview.fast_forward_documents)}, "
        f"local_ahead={len(preview.local_ahead_items)}, "
        f"conflicts={len(preview.conflicts)})."
    )
    for w in preview.warnings:
        safe_w = w.encode("ascii", errors="replace").decode("ascii")
        print(f"[WARN] {safe_w}")


def _emit_pull_result(res: Any, *, as_json: bool) -> None:  # noqa: ANN401
    if as_json:
        print(
            json.dumps(
                {
                    "dry_run": False,
                    "target": res.target_type,
                    "source": res.destination_id,
                    "written_paths": [str(p) for p in res.written_paths],
                    "linked_source_ids": res.linked_source_ids,
                    "fast_forwarded_source_ids": res.fast_forwarded_source_ids,
                    "local_ahead_source_ids": res.local_ahead_source_ids,
                    "conflict_resolutions": res.conflict_resolutions,
                    "skipped_source_ids": res.skipped_source_ids,
                    "warnings": res.warnings,
                },
                indent=2,
                ensure_ascii=True,
            )
        )
        return
    print(
        f"[OK] Pulled {len(res.written_paths)} file(s) from "
        f"{_ascii_safe(res.target_type)}:{_ascii_safe(res.destination_id)} "
        f"(linked={len(res.linked_source_ids)}, "
        f"fast_forwarded={len(res.fast_forwarded_source_ids)}, "
        f"local_ahead={len(res.local_ahead_source_ids)}, "
        f"skipped={len(res.skipped_source_ids)})."
    )
    for w in res.warnings:
        safe_w = w.encode("ascii", errors="replace").decode("ascii")
        print(f"[WARN] {safe_w}")


def handle_pull(args: argparse.Namespace) -> int:
    """Handle pull subcommand for bidirectional target synchronization into Source Library."""
    ws_dir, st_dir, cfg = _resolve_pull_workspace_and_state(args)
    target_backend = str(getattr(args, "target", "notebooklm")).strip()
    source_dest = str(getattr(args, "source", "")).strip()
    if not source_dest:
        print("[ERROR] Source destination cannot be empty.", file=sys.stderr)
        return 1
    folder = str(getattr(args, "folder", "") or "")
    dry_run = bool(getattr(args, "dry_run", False))
    auto_fix = bool(getattr(args, "auto_fix_metadata", False))
    as_json = bool(getattr(args, "json", False))

    try:
        policy = _resolve_pull_conflict_policy(str(getattr(args, "conflict_policy", "keep_both")))
    except ValueError as exc:
        print(f"[ERROR] Invalid conflict policy: {_ascii_safe(exc)}", file=sys.stderr)
        return 1

    normalized_target = target_backend.lower().replace("_", "").replace("-", "").replace(" ", "")
    gateway, pw_error, gw_err = _prepare_pull_gateway(args, normalized_target)
    if gw_err != 0:
        return gw_err

    vault_raw = getattr(args, "vault_dir", None) or (
        getattr(cfg, "obsidian_vault_dir", None) if cfg is not None else None
    )
    vault_path = Path(vault_raw) if vault_raw else None

    httpx_mod = importlib.import_module("httpx")
    src_lib_mod = importlib.import_module("notebookbridge.services.source_library")
    ledger_mod = importlib.import_module("notebookbridge.services.sync_ledger")
    audit_mod = importlib.import_module("notebookbridge.services.metadata_audit")
    pull_mod = importlib.import_module("notebookbridge.services.target_pull")

    try:
        provider = _build_target_provider_lazy(
            target_backend,
            base_url=str(getattr(args, "endpoint", "") or ""),
            api_key=str(getattr(args, "api_key", "") or ""),
            vault_dir=vault_path,
            gateway=gateway,
        )
        service = pull_mod.TargetPullService(
            library_service=src_lib_mod.SourceLibraryService(),
            ledger_service=ledger_mod.SyncLedgerService(st_dir),
            audit_service=audit_mod.MetadataAuditService(),
        )
        if dry_run:
            preview = service.preview_pull(
                provider=provider,
                destination_id=source_dest,
                destination_name=source_dest,
                workspace_dir=ws_dir,
                relative_subdir=folder,
            )
            _emit_pull_preview(preview, as_json=as_json)
            return 0

        res = service.execute_pull(
            provider=provider,
            destination_id=source_dest,
            destination_name=source_dest,
            workspace_dir=ws_dir,
            relative_subdir=folder,
            conflict_policy=policy,
            auto_fix_metadata=auto_fix,
        )
    except (
        ValidationError,
        StateError,
        MetadataAuditError,
        DomainError,
        OSError,
        httpx_mod.HTTPError,
        pw_error,
    ) as exc:
        print(f"[ERROR] Pull failed: {_ascii_safe(exc)}", file=sys.stderr)
        return 1
    finally:
        if gateway is not None and hasattr(gateway, "close"):
            gateway.close()

    _emit_pull_result(res, as_json=as_json)
    return 0


COMMAND_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "test-health": handle_test_health,
    "health": handle_health,
    "library": handle_library,
    "consolidate": handle_consolidate,
    "sync-state": handle_sync_state,
    "bug-report": handle_bug_report,
    "extract-notebook": handle_extract_notebook,
    "gui": handle_gui,
    "web-dashboard": handle_web_dashboard,
    "auth": handle_auth,
    "watch": handle_watch,
    "setup": handle_setup,
    "recommend": handle_recommend,
    "merge": handle_merge,
    "backup": handle_backup,
    "pull": handle_pull,
}


def main(args: list[str] | None = None) -> int:
    """Main CLI entrypoint for NotebookLM dispatcher."""
    if args is None:
        args = sys.argv[1:]

    # Auto-launch GUI if double-clicked or executed with no arguments
    if not args:
        universal_app = importlib.import_module("notebookbridge.gui.universal_app")
        app = universal_app.NotebookBridgeUniversalApp(form_factor="DESKTOP", headless=False)
        app.run()
        return 0

    parser = build_parser()
    try:
        parsed = parser.parse_args(args)
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        return 0 if exc.code is None else 1

    exit_code = 0
    try:
        if parsed.command is None:
            parser.print_help()
        else:
            handler = COMMAND_HANDLERS.get(parsed.command)
            if handler:
                exit_code = handler(parsed)
    except BrokenPipeError:
        with contextlib.suppress(OSError, ValueError):
            fd = sys.stdout.fileno()
            devnull = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(devnull, fd)
            finally:
                os.close(devnull)
        exit_code = 0

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
