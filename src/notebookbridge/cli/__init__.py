"""CLI entrypoint dispatcher for NotebookLM ingestion pipeline."""

from __future__ import annotations

import argparse
import importlib
import ipaddress
import json
import sys
import threading
import webbrowser
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter, ScheduleFrequency
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.adapters.webhook_relay import WebhookRelayHub
from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
from notebookbridge.domain.exceptions import DomainError, StateError, ValidationError
from notebookbridge.domain.models import MutationMetrics, SourceCapacityMetric, SourceDocument
from notebookbridge.domain.watchlist import WatchlistSourceKind
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.notebook_compaction import (
    CompactionResult,
    LocalNotebookExporter,
    SingleNotebookCompactionEngine,
)
from notebookbridge.services.subprocess_guard import SubprocessGuardError
from notebookbridge.services.validation import PreflightValidator
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

__all__ = ["GitHubBugReporter", "create_bug_report", "main"]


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

    # consolidate subcommand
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
        "--compact",
        action="store_true",
        help="Execute single-notebook compaction pipeline",
    )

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
    bug_parser.add_argument("--message", default="Unexpected error", help="Error message")
    bug_parser.add_argument("--traceback", default="", help="Error traceback text")
    bug_parser.add_argument("--out", help="Output Markdown report file path")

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

    return parser


def handle_test_health(args: argparse.Namespace) -> int:
    """Handle test-health subcommand execution."""
    validator = PreflightValidator(min_disk_gb=args.min_disk_gb)
    result = validator.check_environment_health(path=args.path, min_disk_gb=args.min_disk_gb)
    if result.is_valid:
        print(f"Health check passed: {result.metrics}")
        return 0

    print(f"Health check failed: {result.errors}", file=sys.stderr)
    return 1


def handle_consolidate(args: argparse.Namespace) -> int:
    """Handle consolidate subcommand execution."""
    documents: list[SourceDocument] = []
    if args.source_file:
        path = Path(args.source_file)
        if path.exists():
            with path.open(encoding="utf-8") as f:
                raw_data = json.load(f)
                if isinstance(raw_data, list):
                    documents.extend(
                        SourceDocument(
                            id=str(item.get("id", "")),
                            title=str(item.get("title", "")),
                            content=str(item.get("content", "")),
                        )
                        for item in raw_data
                        if isinstance(item, dict)
                    )

    is_compact = getattr(args, "compact", False)
    if is_compact:
        engine = SingleNotebookCompactionEngine()
        result = engine.compact_notebook(
            notebook_name=args.notebook_name,
            sources=documents,
            max_words=args.max_words,
            dry_run=True,
        )
        result.mutation_metrics = replace(result.mutation_metrics, added_count=len(documents))
        print(
            f"Consolidated {len(documents)} document(s) into "
            f"{len(result.consolidated_sources)} bundle(s)."
        )
        print(result.format_metrics_summary())
    else:
        service = ConsolidationService(default_max_words=args.max_words)
        bundles = service.consolidate(
            documents=documents,
            notebook_name=args.notebook_name,
            max_words=args.max_words,
        )
        before_metrics = [SourceCapacityMetric.from_document(d, args.max_words) for d in documents]
        after_metrics = [SourceCapacityMetric.from_document(b, args.max_words) for b in bundles]
        orig_words = sum(m.word_count for m in before_metrics)
        comp_words = sum(m.word_count for m in after_metrics)
        savings = max(0, orig_words - comp_words)
        bundle_red = max(0, len(documents) - len(bundles))
        result = CompactionResult(
            notebook_name=args.notebook_name,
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
        )
        print(f"Consolidated {len(documents)} document(s) into {len(bundles)} bundle(s).")
        print(result.format_metrics_summary())
    return 0


def handle_sync_state(args: argparse.Namespace) -> int:
    """Handle sync-state subcommand execution."""
    repo = JsonStateRepository(file_path=args.state_file)
    state = repo.load()

    if args.source_id:
        state.register_source(
            source_id=args.source_id,
            content_hash=args.content_hash or "a" * 64,
            notebooklm_id=args.notebooklm_id or f"nlm_{args.source_id}",
        )
        repo.save(state)
        print(f"Saved state entry for source_id={args.source_id}")
    else:
        print(f"State loaded: {len(state.entries)} entries.")

    return 0


def handle_bug_report(args: argparse.Namespace) -> int:
    """Handle bug-report subcommand execution."""
    out_path = Path(args.out) if args.out else None
    markdown_body, github_url = create_bug_report(
        error_message=args.message,
        traceback_str=args.traceback,
        output_path=out_path,
    )
    print("Generated Bug Report:")
    print(markdown_body)
    print(f"\nGitHub Issue URL: {github_url}")
    return 0


def handle_extract_notebook(args: argparse.Namespace) -> int:
    """Handle extract-notebook subcommand execution."""
    exporter = LocalNotebookExporter()
    try:
        written_files = exporter.extract_notebook_sources(
            notebook_name_or_id=args.notebook,
            output_dir=args.output_dir,
            compact=args.compact,
            max_words=args.max_words,
        )
    except ValidationError as exc:
        print(f"Extraction failed: {exc}", file=sys.stderr)
        return 1
    else:
        print(
            f"Successfully extracted {len(written_files)} source document(s) to {args.output_dir}."
        )
        return 0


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
        kwargs["desktop_smoke_timeout"] = float(desktop_smoke_timeout)
    universal_app.run_universal_app(**kwargs)
    return 0


def handle_web_dashboard(args: argparse.Namespace) -> int:
    """Handle web-dashboard subcommand execution by serving the FastAPI WebDashboard."""
    web_dashboard = importlib.import_module("notebookbridge.gui.web_dashboard")
    host = str(getattr(args, "host", "127.0.0.1"))
    port = int(getattr(args, "port", 8000))
    timer: threading.Timer | None = None
    if not getattr(args, "no_browser", False):
        browser_host = "127.0.0.1" if host == str(ipaddress.IPv4Address(0)) else host
        url = f"http://{browser_host}:{port}"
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
    gateway_module = importlib.import_module("notebookbridge.adapters.playwright_gateway")
    gateway = gateway_module.PlaywrightNotebookLMGateway(
        user_data_dir=args.user_data_dir,
        headless=bool(args.headless),
    )
    try:
        gateway.authenticate(timeout_ms=int(args.timeout * 1000))
    except DomainError as exc:
        print(f"Authentication failed: {exc}", file=sys.stderr)
        return 1
    finally:
        gateway.close()
    resolved_dir = getattr(gateway, "user_data_dir", args.user_data_dir)
    print(f"Authenticated NotebookLM session in {resolved_dir}")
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
            print(f"  - [{s.summary_id}] Saved to: {s.archive_path}")


def _handle_watch_schedule_ops(args: argparse.Namespace) -> int | None:
    if not (
        getattr(args, "install_schedule", False)
        or getattr(args, "uninstall_schedule", False)
        or getattr(args, "schedule_status", False)
    ):
        return None

    try:
        if getattr(args, "install_schedule", False):
            adapter = OSSchedulerAdapter()
            freq = ScheduleFrequency(args.schedule_frequency)
            status = adapter.install_schedule(frequency=freq, notebook=args.notebook)
            print(
                f"Installed OS schedule (backend: {status.backend}, frequency: {status.frequency})."
            )
            if status.warning:
                print(f"Warning: {status.warning}")
            return 0

        if getattr(args, "uninstall_schedule", False):
            adapter = OSSchedulerAdapter()
            status = adapter.uninstall_schedule()
            print(f"Uninstalled OS schedule (backend: {status.backend}).")
            return 0

        if getattr(args, "schedule_status", False):
            adapter = OSSchedulerAdapter()
            status = adapter.get_status()
            if status.installed:
                print(
                    f"OS schedule is active (backend: {status.backend}, "
                    f"frequency: {status.frequency}, command: {status.command})."
                )
            else:
                print(f"OS schedule is not installed (backend: {status.backend}).")
            if status.warning:
                print(f"Warning: {status.warning}")
            return 0
    except (SubprocessGuardError, OSError, ValueError) as exc:
        print(f"Schedule operation failed: {exc}", file=sys.stderr)
        return 1

    return None


def handle_watch(args: argparse.Namespace) -> int:  # noqa: C901, PLR0912
    """Handle watch subcommand for watchlist monitoring, polling, and change summarization."""
    schedule_code = _handle_watch_schedule_ops(args)
    if schedule_code is not None:
        return schedule_code

    try:
        watchlist_file = Path(args.watchlist_file)
        repo = AtomicWatchlistRepository(file_path=watchlist_file)

        webhook_hub: WebhookRelayHub | None = None
        if args.webhook_url:
            webhook_hub = WebhookRelayHub(
                endpoints=[args.webhook_url],
                secret=args.webhook_secret or "default_secret",
            )

        service = WatchlistMonitorService(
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
            print(f"Registered watchlist entry: id={entry.entry_id} uri={entry.target_uri}")

        if args.remove:
            if not service.remove_entry(args.remove):
                print(f"Watchlist entry '{args.remove}' not found.", file=sys.stderr)
                return 1
            print(f"Removed watchlist entry: {args.remove}")

        if args.list:
            entries = service.list_entries()
            if not entries:
                print("No watchlist entries configured.")
            else:
                print(f"Watchlist contains {len(entries)} entry/entries:")
                for e in entries:
                    print(
                        f"- [{e.entry_id}] {e.title} ({e.source_kind.value}) "
                        f"-> {e.target_uri} (interval: {e.interval_seconds}s)"
                    )

        if args.run_once:
            _run_watch_poll(service, args, webhook_hub)

        if not (args.add or args.remove or args.list or args.run_once):
            entries = service.list_entries()
            print(f"Watchlist loaded: {len(entries)} entries. Use --help to view options.")
    except (ValidationError, StateError, DomainError, KeyError, ValueError) as exc:
        print(f"Watchlist operation failed: {exc}", file=sys.stderr)
        return 1
    else:
        return 0


COMMAND_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "test-health": handle_test_health,
    "consolidate": handle_consolidate,
    "sync-state": handle_sync_state,
    "bug-report": handle_bug_report,
    "extract-notebook": handle_extract_notebook,
    "gui": handle_gui,
    "web-dashboard": handle_web_dashboard,
    "auth": handle_auth,
    "watch": handle_watch,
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

    if parsed.command is None:
        parser.print_help()
        return 0

    handler = COMMAND_HANDLERS.get(parsed.command)
    if handler:
        return handler(parsed)

    return 0


if __name__ == "__main__":
    sys.exit(main())
