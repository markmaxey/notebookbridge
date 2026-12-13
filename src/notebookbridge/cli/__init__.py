"""CLI entrypoint dispatcher for NotebookLM ingestion pipeline."""

import argparse
import importlib
import ipaddress
import json
import sys
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.cli.bug_reporter import GitHubBugReporter, create_bug_report
from notebookbridge.domain.exceptions import DomainError, ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.validation import PreflightValidator

__all__ = ["GitHubBugReporter", "create_bug_report", "main"]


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

    service = ConsolidationService(default_max_words=args.max_words)
    bundles = service.consolidate(
        documents=documents,
        notebook_name=args.notebook_name,
        max_words=args.max_words,
    )
    print(f"Consolidated {len(documents)} document(s) into {len(bundles)} bundle(s).")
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
    is_desktop = not getattr(args, "mobile", False)
    is_web = bool(getattr(args, "web", False))
    host = str(getattr(args, "host", "127.0.0.1"))
    port = int(getattr(args, "port", 8550))
    open_browser = not bool(getattr(args, "no_browser", False))
    universal_app.run_universal_app(
        desktop=is_desktop,
        web=is_web,
        host=host,
        port=port,
        open_browser=open_browser,
    )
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


COMMAND_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "test-health": handle_test_health,
    "consolidate": handle_consolidate,
    "sync-state": handle_sync_state,
    "bug-report": handle_bug_report,
    "extract-notebook": handle_extract_notebook,
    "gui": handle_gui,
    "web-dashboard": handle_web_dashboard,
    "auth": handle_auth,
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
