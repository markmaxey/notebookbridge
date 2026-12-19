"""BDD step definitions for Feature 37.2: Interactive Cloud Drive Browser."""

from __future__ import annotations

import json
import mimetypes
import threading
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.cloud_storage import (
    CloudDriveBrowserService,
    CloudDriveItem,
    CloudDrivePage,
    CloudStorageFactory,
    DropboxScraper,
    GoogleDriveScraper,
    OneDriveScraper,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.services.auth_sessions import AuthSessionManager

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.domain.models import SourceDocument

scenarios("../../features/sources_discovery/cloud_drive_browser.feature")


@pytest.fixture
def browser_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Fixture providing isolated local cloud mounts and remote mock state."""
    # 1. Local mounted folders (discovered via AuthSessionManager.detect_local_cloud_folders)
    gdrive_mount = tmp_path / "GoogleDrive"
    gdrive_mount.mkdir()
    projects_dir = gdrive_mount / "Projects"
    projects_dir.mkdir()
    (projects_dir / "architecture.md").write_text("# Architecture Document", encoding="utf-8")
    (projects_dir / "notes.txt").write_text("Local text notes", encoding="utf-8")

    empty_dir = gdrive_mount / "empty_folder"
    empty_dir.mkdir()

    unsupported_dir = gdrive_mount / "unsupported_folder"
    unsupported_dir.mkdir()
    (unsupported_dir / "binary.exe").write_bytes(b"\x00\x01\x02\x03")

    dropbox_mount = tmp_path / "Dropbox"
    dropbox_mount.mkdir()
    (dropbox_mount / "sync_file.md").write_text("# Dropbox Sync File", encoding="utf-8")

    monkeypatch.setenv("GOOGLE_DRIVE_PATH", str(gdrive_mount))
    monkeypatch.setenv("DROPBOX_PATH", str(dropbox_mount))
    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "ONEDRIVE_PATH"):
        monkeypatch.delenv(env_key, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "empty_home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "empty_home"))

    # 2. Remote items simulation (500+ items across batches + pagination for onedrive)
    remote_tree: dict[str, Any] = {
        "root": {
            "folder_path": "/",
            "items": [
                {
                    "id": "folder_large",
                    "name": "LargeLibrary",
                    "item_type": "folder",
                    "path": "/LargeLibrary",
                },
                {
                    "id": "file_remote_root",
                    "name": "remote_overview.md",
                    "item_type": "file",
                    "path": "/remote_overview.md",
                    "size_bytes": 128,
                    "download_url": "https://remote.test/download/remote_overview.md",
                },
                {
                    "id": "folder_empty_remote",
                    "name": "empty_remote",
                    "item_type": "folder",
                    "path": "/empty_remote",
                },
                {
                    "id": "folder_paginated",
                    "name": "PaginatedDocs",
                    "item_type": "folder",
                    "path": "/PaginatedDocs",
                },
            ],
        },
        "empty_remote": {
            "folder_path": "/empty_remote",
            "items": [],
        },
        "folder_paginated": {
            "folder_path": "/PaginatedDocs",
            "items": [
                {
                    "id": "pag_1",
                    "name": "notes.md",
                    "item_type": "file",
                    "path": "/PaginatedDocs/notes.md",
                    "size_bytes": 64,
                    "download_url": "https://remote.test/download/pag_1_notes.md",
                },
            ],
            "next_cursor": "cursor_page_2",
        },
        "folder_paginated::cursor_page_2": {
            "folder_path": "/PaginatedDocs",
            "items": [
                {
                    "id": "pag_2",
                    "name": "notes.md",
                    "item_type": "file",
                    "path": "/PaginatedDocs/sub/notes.md",
                    "size_bytes": 72,
                    "download_url": "https://remote.test/download/pag_2_notes.md",
                },
            ],
            "next_cursor": None,
        },
        "folder_large": {
            "folder_path": "/LargeLibrary",
            "items": [
                {
                    "id": f"batch_{b}",
                    "name": f"Batch_{b}",
                    "item_type": "folder",
                    "path": f"/LargeLibrary/Batch_{b}",
                }
                for b in range(1, 6)
            ],
        },
    }

    # Populate 5 batches with 105 files each -> 525 files
    for b in range(1, 6):
        batch_items = []
        for i in range(1, 106):
            doc_idx = (b - 1) * 105 + i
            batch_items.append(
                {
                    "id": f"doc_{doc_idx:04d}",
                    "name": f"document_{doc_idx:04d}.md",
                    "item_type": "file",
                    "path": f"/LargeLibrary/Batch_{b}/document_{doc_idx:04d}.md",
                    "size_bytes": 256,
                    "download_url": f"https://remote.test/download/doc_{doc_idx:04d}.md",
                }
            )
        remote_tree[f"batch_{b}"] = {
            "folder_path": f"/LargeLibrary/Batch_{b}",
            "items": batch_items,
        }

    fetcher_call_log: list[str] = []

    def mock_fetcher(
        provider_or_target: str,
        folder_id: str | None = None,
        cursor: str | None = None,
    ) -> str:
        target = folder_id if folder_id is not None else provider_or_target
        lookup_key = f"{target}::{cursor}" if cursor else target
        fetcher_call_log.append(f"{provider_or_target}:{lookup_key}")
        if lookup_key in remote_tree:
            return json.dumps(remote_tree[lookup_key])
        if target in remote_tree:
            return json.dumps(remote_tree[target])
        if "https://remote.test/download/" in target:
            file_name = target.rsplit("/", maxsplit=1)[-1]
            return f"# Content of {file_name}"
        msg = f"Remote 404: {lookup_key}"
        raise ValueError(msg)

    auth_manager = AuthSessionManager(base_dir=tmp_path / "auth_base")

    return {
        "tmp_path": tmp_path,
        "gdrive_mount": gdrive_mount,
        "dropbox_mount": dropbox_mount,
        "remote_tree": remote_tree,
        "mock_fetcher": mock_fetcher,
        "fetcher_call_log": fetcher_call_log,
        "auth_manager": auth_manager,
    }


@given(
    "an authenticated CloudDriveBrowserService for Google Drive, Dropbox, or OneDrive",
    target_fixture="service_context",
)
def given_authenticated_service(browser_context: dict[str, Any]) -> dict[str, Any]:
    """Initialize CloudDriveBrowserService relying on AuthSessionManager OS detection."""
    service = CloudDriveBrowserService(
        auth_manager=browser_context["auth_manager"],
        fetcher=browser_context["mock_fetcher"],
    )

    return {
        **browser_context,
        "service": service,
        "nav_results": {},
        "scan_results": {},
        "progress_counts": [],
        "errors": {},
    }


class _MockDomPage:
    """Minimal Playwright Page mock exercising goto, condition-based waits, and evaluate."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def goto(self, url: str) -> None:
        self.events.append(("goto", url))

    def wait_for_load_state(self, state: str) -> None:
        self.events.append(("wait_for_load_state", state))

    def wait_for_selector(self, selector: str, timeout: int | None = None) -> None:
        _ = timeout
        self.events.append(("wait_for_selector", selector))

    def evaluate(self, script: str) -> list[dict[str, Any]]:
        label = "dom_script" if "querySelectorAll" in script else script
        self.events.append(("evaluate", label))
        return [
            {
                "id": "dom_1",
                "name": "dom_report.md",
                "item_type": "file",
                "download_url": "https://remote.test/dom_report.md",
            }
        ]


def _exercise_playwright_dom_and_profile(service_context: dict[str, Any]) -> None:
    """Exercise _browse_with_page DOM flow and _browse_via_playwright_profile lifecycle."""
    dom_page = _MockDomPage()
    dom_page_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        page=dom_page,
        local_folders={},
    )
    service_context["nav_results"]["dom_dropbox_root"] = dom_page_service.list_folder(
        "dropbox", "root"
    )
    service_context["nav_results"]["dom_dropbox_sub"] = dom_page_service.list_folder(
        "dropbox", "Projects/Specs"
    )
    service_context["nav_results"]["dom_gdrive_root"] = dom_page_service.list_folder(
        "gdrive", "root"
    )
    service_context["nav_results"]["dom_gdrive_sub"] = dom_page_service.list_folder(
        "gdrive", "folder_abc"
    )
    service_context["dom_events"] = dom_page.events

    connected_auth = AuthSessionManager(base_dir=service_context["tmp_path"] / "connected_auth")
    onedrive_profile_dir = connected_auth.get_profile_dir("onedrive")
    onedrive_profile_dir.mkdir(parents=True, exist_ok=True)
    (onedrive_profile_dir / "storage_state.json").write_text('{"cookies": []}', encoding="utf-8")
    stale_lock = onedrive_profile_dir / "SingletonLock"
    stale_lock.write_text("stale", encoding="utf-8")

    profile_dom_page = _MockDomPage()
    context_calls: list[dict[str, Any]] = []

    class MockBrowserContext:
        def __init__(self) -> None:
            self.pages: list[Any] = []
            self.closed = False

        def new_page(self) -> _MockDomPage:
            return profile_dom_page

        def close(self) -> None:
            self.closed = True

    mock_ctx = MockBrowserContext()

    def mock_context_factory(*, profile_dir: Path, headless: bool) -> MockBrowserContext:
        context_calls.append({"profile_dir": profile_dir, "headless": headless})
        return mock_ctx

    profile_service = CloudDriveBrowserService(
        auth_manager=connected_auth,
        local_folders={},
        context_factory=mock_context_factory,
    )
    service_context["nav_results"]["profile_onedrive"] = profile_service.list_folder(
        "onedrive", "folder_xyz"
    )
    service_context["profile_check"] = {
        "stale_lock_exists": stale_lock.exists(),
        "context_calls": context_calls,
        "expected_profile_dir": onedrive_profile_dir,
        "context_closed": mock_ctx.closed,
        "dom_events": profile_dom_page.events,
    }


def _exercise_fetcher_download_paths(service_context: dict[str, Any]) -> None:
    """Exercise 2-arg/1-arg fetcher downloads, dot-name hardening, and error propagation."""
    two_arg_calls: list[tuple[str, str]] = []

    def strict_two_arg_fetcher(provider: str, target: str) -> str:
        two_arg_calls.append((provider, target))
        return f"2-arg content for {provider}:{target}"

    two_arg_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        fetcher=strict_two_arg_fetcher,
        local_folders={},
    )
    two_arg_dest = service_context["tmp_path"] / "two_arg_dest"
    two_arg_docs = two_arg_service.download_items(
        "onedrive",
        [
            CloudDriveItem(
                item_id="id_2arg",
                name="two_arg.md",
                item_type="file",
                path="/two_arg.md",
                download_url="https://remote.test/two_arg.md",
            ),
            CloudDriveItem(
                item_id="id_dotdot",
                name="..",
                item_type="file",
                path="/..",
                download_url="https://remote.test/dotdot.txt",
            ),
        ],
        two_arg_dest,
    )
    service_context["two_arg_check"] = {
        "calls": two_arg_calls,
        "docs": two_arg_docs,
        "dest_dir": two_arg_dest,
    }

    def strict_one_arg_fetcher(target: str) -> str:
        return f"1-arg content for {target}"

    one_arg_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        fetcher=strict_one_arg_fetcher,
        local_folders={},
    )
    service_context["one_arg_docs"] = one_arg_service.download_items(
        "onedrive",
        [
            CloudDriveItem(
                item_id="id_1arg",
                name="one_arg.md",
                item_type="file",
                path="/one_arg.md",
                download_url="https://remote.test/one_arg.md",
            )
        ],
        service_context["tmp_path"] / "one_arg_dest",
    )

    def failing_fetcher(provider: str, target: str) -> str:
        _ = provider, target
        msg = "simulated download failure"
        raise TypeError(msg)

    failing_fetcher_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        fetcher=failing_fetcher,
        local_folders={},
    )
    try:
        failing_fetcher_service.download_items(
            "onedrive",
            [
                CloudDriveItem(
                    item_id="id_fail",
                    name="fail.md",
                    item_type="file",
                    path="/fail.md",
                    download_url="https://remote.test/fail.md",
                )
            ],
            service_context["tmp_path"] / "fail_fetcher_dest",
        )
    except ValidationError as err:
        service_context["errors"]["fetcher_download_fail"] = str(err)


def _exercise_http_download_paths(
    service_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise httpx fallback download success and ValidationError propagation."""
    http_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        local_folders={},
    )

    class FakeHttpResponse:
        def __init__(self, payload: bytes) -> None:
            self.content = payload

        def raise_for_status(self) -> None:
            return None

    def fake_httpx_get_ok(
        url: str, *, timeout: float = 15.0, follow_redirects: bool = True
    ) -> FakeHttpResponse:
        _ = url, timeout, follow_redirects
        return FakeHttpResponse(b"# HTTP Downloaded Content")

    monkeypatch.setattr(httpx, "get", fake_httpx_get_ok)
    http_dest = service_context["tmp_path"] / "http_dest"
    service_context["http_docs"] = http_service.download_items(
        "onedrive",
        [
            CloudDriveItem(
                item_id="http_1",
                name="http_doc.md",
                item_type="file",
                path="/http_doc.md",
                download_url="https://remote.test/http_doc.md",
            )
        ],
        http_dest,
    )
    service_context["http_dest"] = http_dest

    def fake_httpx_get_fail(
        url: str, *, timeout: float = 15.0, follow_redirects: bool = True
    ) -> FakeHttpResponse:
        _ = url, timeout, follow_redirects
        msg = "connection refused"
        raise httpx.ConnectError(msg)

    monkeypatch.setattr(httpx, "get", fake_httpx_get_fail)
    try:
        http_service.download_items(
            "onedrive",
            [
                CloudDriveItem(
                    item_id="http_fail",
                    name="http_fail.md",
                    item_type="file",
                    path="/http_fail.md",
                    download_url="https://remote.test/http_fail.md",
                )
            ],
            service_context["tmp_path"] / "http_fail_dest",
        )
    except ValidationError as err:
        service_context["errors"]["http_download_fail"] = str(err)


@when("the user navigates into nested folders and initiates a recursive folder scan")
def when_navigates_and_scans(
    service_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise list_folder and scan_folder_recursive across local and remote paths."""
    service: CloudDriveBrowserService = service_context["service"]

    # 1. Local navigation (Google Drive & Dropbox auto-detected via AuthSessionManager)
    service_context["nav_results"]["gdrive_root"] = service.list_folder("gdrive", "root")
    service_context["nav_results"]["gdrive_projects"] = service.list_folder("gdrive", "Projects")
    service_context["nav_results"]["dropbox_root"] = service.list_folder("dropbox", "root")

    # 2. Remote navigation (OneDrive fallback when no local mount exists)
    service_context["nav_results"]["onedrive_root"] = service.list_folder("onedrive", "root")

    # 3. Recursive folder scan with live progress tracking (500+ items on OneDrive)
    progress_counts: list[int] = []
    service_context["scan_results"]["onedrive_large"] = service.scan_folder_recursive(
        "onedrive",
        "folder_large",
        progress_callback=progress_counts.append,
    )
    service_context["progress_counts"] = progress_counts

    # 4. Paginated remote scan + duplicate filename collision avoidance
    paginated_items = service.scan_folder_recursive("onedrive", "folder_paginated")
    service_context["scan_results"]["onedrive_paginated"] = paginated_items
    remote_dest_dir = service_context["tmp_path"] / "downloaded_remote"
    service_context["remote_downloaded_docs"] = service.download_items(
        "onedrive", paginated_items, remote_dest_dir
    )
    service_context["remote_dest_dir"] = remote_dest_dir

    # 5. Recursive scan with cancellation support
    cancel_event = threading.Event()
    cancel_progress: list[int] = []

    def on_cancel_progress(count: int) -> None:
        cancel_progress.append(count)
        if count >= 15:
            cancel_event.set()

    service_context["scan_results"]["cancelled_items"] = service.scan_folder_recursive(
        "onedrive",
        "folder_large",
        cancel_event=cancel_event,
        progress_callback=on_cancel_progress,
    )
    service_context["cancel_progress"] = cancel_progress

    # 6. Local recursive folder scan + download (Google Drive)
    gdrive_items = service.scan_folder_recursive("gdrive", "root")
    service_context["scan_results"]["gdrive_all"] = gdrive_items
    dest_dir = service_context["tmp_path"] / "downloaded_sources"
    service_context["downloaded_docs"] = service.download_items("gdrive", gdrive_items, dest_dir)
    service_context["download_dest_dir"] = dest_dir

    # 7. Injectable Playwright page fallback (list_folder duck-typing)
    class MockPlaywrightPage:
        def list_folder(self, folder_id: str, cursor: str | None = None) -> dict[str, Any]:
            _ = cursor
            return {
                "folder_path": f"/{folder_id}",
                "items": [
                    {
                        "id": "pw_1",
                        "name": "playwright_doc.md",
                        "item_type": "file",
                        "path": "/playwright_doc.md",
                        "size_bytes": 42,
                    }
                ],
            }

    page_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        page=MockPlaywrightPage(),
        local_folders={},
    )
    service_context["nav_results"]["page_onedrive"] = page_service.list_folder("onedrive", "root")

    # 7b-7e. Playwright DOM/profile, fetcher arity/hardening, and httpx fallback paths
    _exercise_playwright_dom_and_profile(service_context)
    _exercise_fetcher_download_paths(service_context)
    _exercise_http_download_paths(service_context, monkeypatch)

    # 8. Unauthenticated remote access without fetcher or local mount consumes get_profile_dir
    unauth_service = CloudDriveBrowserService(
        auth_manager=service_context["auth_manager"],
        local_folders={},
    )
    try:
        unauth_service.list_folder("onedrive", "root")
    except ValidationError as err:
        service_context["errors"]["unauth_onedrive"] = str(err)

    # 9. Empty / unsupported folder error states (EC-37-01)
    for key, prov, folder in (
        ("empty_local", "gdrive", "empty_folder"),
        ("unsupported_local", "gdrive", "unsupported_folder"),
        ("empty_remote", "onedrive", "empty_remote"),
    ):
        try:
            service.scan_folder_recursive(prov, folder)
        except ValidationError as err:
            service_context["errors"][key] = str(err)


@then(
    "CloudDriveBrowserService lists folders and files cleanly and prioritizes mounted local sync "
    "folders when present"
)
def then_lists_cleanly_and_prioritizes_local(service_context: dict[str, Any]) -> None:
    """Verify local sync folder precedence, item structure, and scraper fallback."""
    service: CloudDriveBrowserService = service_context["service"]
    gdrive_root: CloudDrivePage = service_context["nav_results"]["gdrive_root"]
    gdrive_projects: CloudDrivePage = service_context["nav_results"]["gdrive_projects"]
    dropbox_root: CloudDrivePage = service_context["nav_results"]["dropbox_root"]
    page_onedrive: CloudDrivePage = service_context["nav_results"]["page_onedrive"]
    call_log: list[str] = service_context["fetcher_call_log"]

    # 1. Structure validation
    assert isinstance(gdrive_root, CloudDrivePage)
    assert gdrive_root.folder_id == "root"
    item_names = {item.name for item in gdrive_root.items}
    assert {"Projects", "empty_folder", "unsupported_folder"} <= item_names

    proj_item = next(it for it in gdrive_root.items if it.name == "Projects")
    assert proj_item.item_type == "folder"
    assert isinstance(proj_item, CloudDriveItem)

    file_items = [it for it in gdrive_projects.items if it.item_type == "file"]
    file_names = {it.name for it in file_items}
    assert {"architecture.md", "notes.txt"} <= file_names
    arch_item = next(it for it in file_items if it.name == "architecture.md")
    assert arch_item.size_bytes > 0
    assert arch_item.modified_at != ""
    assert "markdown" in arch_item.mime_type or "text" in arch_item.mime_type

    assert any(it.name == "sync_file.md" for it in dropbox_root.items)
    assert any(it.name == "playwright_doc.md" for it in page_onedrive.items)

    # 1b. Playwright DOM evaluation + provider home/folder URL + profile launch verification
    dom_events: list[tuple[str, str]] = service_context["dom_events"]
    goto_urls = [val for kind, val in dom_events if kind == "goto"]
    assert goto_urls == [
        "https://www.dropbox.com/home",
        "https://www.dropbox.com/home/Projects/Specs",
        "https://drive.google.com/drive/my-drive",
        "https://drive.google.com/drive/folders/folder_abc",
    ]
    assert dom_events[0:4] == [
        ("goto", "https://www.dropbox.com/home"),
        ("wait_for_load_state", "domcontentloaded"),
        ("wait_for_selector", "[data-item-id], [data-id], [data-resource-id]"),
        ("evaluate", "dom_script"),
    ]
    for nav_key in ("dom_dropbox_root", "dom_dropbox_sub", "dom_gdrive_root", "dom_gdrive_sub"):
        dom_page_res: CloudDrivePage = service_context["nav_results"][nav_key]
        assert any(it.name == "dom_report.md" for it in dom_page_res.items)

    profile_check = service_context["profile_check"]
    assert profile_check["stale_lock_exists"] is False
    assert profile_check["context_calls"] == [
        {"profile_dir": profile_check["expected_profile_dir"], "headless": True}
    ]
    assert profile_check["context_closed"] is True
    assert profile_check["dom_events"] == [
        ("goto", "https://onedrive.live.com/?id=folder_xyz"),
        ("wait_for_load_state", "domcontentloaded"),
        ("wait_for_selector", "[data-item-id], [data-id], [data-resource-id]"),
        ("evaluate", "dom_script"),
    ]
    profile_onedrive: CloudDrivePage = service_context["nav_results"]["profile_onedrive"]
    assert any(it.name == "dom_report.md" for it in profile_onedrive.items)

    # 2. Local Precedence verification via AuthSessionManager.detect_local_cloud_folders():
    gdrive_remote_calls = [c for c in call_log if c.startswith(("gdrive:", "dropbox:"))]
    assert len(gdrive_remote_calls) == 0, f"Local mount was bypassed: {gdrive_remote_calls}"
    assert service.is_local_sync_available("gdrive") is True
    assert service.is_local_sync_available("dropbox") is True
    assert service.is_local_sync_available("onedrive") is False
    unauth_err = service_context["errors"]["unauth_onedrive"]
    assert "Sign in to Microsoft OneDrive to continue" in unauth_err

    # 3. Share-link scraper fallback preservation
    g_scraper = CloudStorageFactory.get_scraper("https://drive.google.com/file/d/123/view")
    assert isinstance(g_scraper, GoogleDriveScraper)

    one_scraper = CloudStorageFactory.get_scraper("https://1drv.ms/u/s!Anb123")
    assert isinstance(one_scraper, OneDriveScraper)

    drop_scraper = CloudStorageFactory.get_scraper("https://www.dropbox.com/s/abc/note.md")
    assert isinstance(drop_scraper, DropboxScraper)


@then(
    "scan_folder_recursive reports live file counts, supports cancellation, and downloads "
    "selected SourceDocuments"
)
def then_scan_recursive_and_downloads(service_context: dict[str, Any]) -> None:
    """Verify 500+ scale traversal, live progress tracking, cancellation, and download_items."""
    large_items: list[CloudDriveItem] = service_context["scan_results"]["onedrive_large"]
    paginated_items: list[CloudDriveItem] = service_context["scan_results"]["onedrive_paginated"]
    progress_counts: list[int] = service_context["progress_counts"]
    cancelled_items: list[CloudDriveItem] = service_context["scan_results"]["cancelled_items"]
    downloaded_docs: list[SourceDocument] = service_context["downloaded_docs"]
    remote_docs: list[SourceDocument] = service_context["remote_downloaded_docs"]
    dest_dir: Path = service_context["download_dest_dir"]
    remote_dest_dir: Path = service_context["remote_dest_dir"]

    # 1. 500+ scale scan verification
    assert len(large_items) == 525, f"Expected 525 scanned items, got {len(large_items)}"
    assert all(it.item_type == "file" for it in large_items)

    # 2. Pagination + duplicate filename collision avoidance
    assert [it.item_id for it in paginated_items] == ["pag_1", "pag_2"]
    assert len(remote_docs) == 2
    assert all(doc.metadata.origin_provider == "onedrive" for doc in remote_docs)
    assert all(doc.metadata.is_local is False for doc in remote_docs)
    saved_remote_files = sorted(p.name for p in remote_dest_dir.iterdir())
    assert len(saved_remote_files) == 2
    assert {doc.content for doc in remote_docs} == {
        "# Content of pag_1_notes.md",
        "# Content of pag_2_notes.md",
    }

    # 3. Live progress callbacks verification
    assert len(progress_counts) == 525
    assert progress_counts[0] == 1
    assert progress_counts[-1] == 525
    assert progress_counts == sorted(progress_counts)

    # 4. Cancellation support verification
    assert len(cancelled_items) >= 15
    assert len(cancelled_items) < 525, "Cancellation did not halt scan early"

    # 5. Local download items to SourceDocuments verification
    assert len(downloaded_docs) == 2  # architecture.md and notes.txt
    doc_titles = {doc.title for doc in downloaded_docs}
    assert {"architecture.md", "notes.txt"} <= doc_titles

    arch_doc = next(doc for doc in downloaded_docs if doc.title == "architecture.md")
    assert arch_doc.content == "# Architecture Document"
    assert arch_doc.metadata.origin_provider == "gdrive"
    assert arch_doc.metadata.is_local is True
    assert (dest_dir / "architecture.md").exists()
    assert (dest_dir / "architecture.md").read_text(encoding="utf-8") == "# Architecture Document"

    # 6. 2-arg and 1-arg fetcher download + dot-name hardening + explicit ValidationError on failure
    two_arg_check = service_context["two_arg_check"]
    assert two_arg_check["calls"] == [
        ("onedrive", "https://remote.test/two_arg.md"),
        ("onedrive", "https://remote.test/dotdot.txt"),
    ]
    two_arg_docs: list[SourceDocument] = two_arg_check["docs"]
    assert two_arg_docs[0].content == "2-arg content for onedrive:https://remote.test/two_arg.md"
    assert two_arg_docs[1].metadata.filename == "untitled"
    assert (two_arg_check["dest_dir"] / "untitled").is_file()

    one_arg_docs: list[SourceDocument] = service_context["one_arg_docs"]
    assert one_arg_docs[0].content == "1-arg content for https://remote.test/one_arg.md"

    errors = service_context["errors"]
    assert "Failed to download cloud item" in errors["fetcher_download_fail"]

    # 7. httpx fallback download success and ValidationError on HTTP failure
    http_docs: list[SourceDocument] = service_context["http_docs"]
    assert len(http_docs) == 1
    assert http_docs[0].content == "# HTTP Downloaded Content"
    assert (service_context["http_dest"] / "http_doc.md").read_text(
        encoding="utf-8"
    ) == "# HTTP Downloaded Content"
    assert "Failed to download cloud item" in errors["http_download_fail"]


@then(
    "empty folders display \"No supported files found in '<folder>'\" instead of failing silently"
)
def then_empty_folders_display_message(service_context: dict[str, Any]) -> None:
    """Verify EC-37-01 explicit error message on empty folders or folders with 0 supported files."""
    errors = service_context["errors"]

    assert "empty_local" in errors
    assert "No supported files found in 'empty_folder'" in errors["empty_local"]

    assert "unsupported_local" in errors
    assert "No supported files found in 'unsupported_folder'" in errors["unsupported_local"]

    assert "empty_remote" in errors
    assert "No supported files found in 'empty_remote'" in errors["empty_remote"]


@pytest.fixture
def mime_fallback_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Fixture simulating Windows CI where OS mimetypes lacks .md/.markdown registry entries."""
    gdrive_mount = tmp_path / "GoogleDriveMime"
    gdrive_mount.mkdir()
    (gdrive_mount / "architecture.md").write_text("# Architecture", encoding="utf-8")
    (gdrive_mount / "design.markdown").write_text("# Design", encoding="utf-8")
    (gdrive_mount / "notes.txt").write_text("Notes", encoding="utf-8")

    monkeypatch.setenv("GOOGLE_DRIVE_PATH", str(gdrive_mount))
    monkeypatch.delenv("DROPBOX_PATH", raising=False)
    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "ONEDRIVE_PATH"):
        monkeypatch.delenv(env_key, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "empty_home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "empty_home"))

    def _no_mime(*args: Any, **kwargs: Any) -> tuple[None, None]:
        del args, kwargs
        return (None, None)

    monkeypatch.setattr(mimetypes, "guess_type", _no_mime)

    def _remote_fetcher(provider: str, folder_id: str, cursor: str | None = None) -> dict[str, Any]:
        del folder_id, cursor
        if provider == "dropbox":
            return {
                "folder_path": "/",
                "items": [
                    {
                        "id": "remote_md_1",
                        "name": "remote_spec.md",
                        "item_type": "file",
                        "path": "/remote_spec.md",
                        "size_bytes": 42,
                    }
                ],
            }
        return {"folder_path": "/", "items": []}

    auth = AuthSessionManager(base_dir=tmp_path / "auth_base")
    service = CloudDriveBrowserService(auth_manager=auth, fetcher=_remote_fetcher)
    return {"service": service}


@given(
    "a local cloud folder and remote payload containing Markdown files when OS mimetypes "
    "returns None"
)
def given_cloud_folder_without_os_mime_mapping(mime_fallback_context: dict[str, Any]) -> None:
    """Confirm OS mimetypes returns None for .md under simulated Windows registry absence."""
    assert mimetypes.guess_type("architecture.md") == (None, None)
    assert "service" in mime_fallback_context


@when("CloudDriveBrowserService lists the local and remote folders")
def when_list_local_and_remote_mime(mime_fallback_context: dict[str, Any]) -> None:
    """List both local Google Drive mount and remote Dropbox folder."""
    service: CloudDriveBrowserService = mime_fallback_context["service"]
    mime_fallback_context["local_page"] = service.list_folder("gdrive", "root")
    mime_fallback_context["remote_page"] = service.list_folder("dropbox", "root")


@then("Markdown items resolve to text/markdown instead of application/octet-stream")
def then_markdown_items_resolve_to_text_markdown(mime_fallback_context: dict[str, Any]) -> None:
    """Verify deterministic text/markdown and text/plain MIME resolution without OS registry."""
    local_items = {it.name: it for it in mime_fallback_context["local_page"].items}
    remote_items = {it.name: it for it in mime_fallback_context["remote_page"].items}

    assert local_items["architecture.md"].mime_type == "text/markdown"
    assert local_items["design.markdown"].mime_type == "text/markdown"
    assert local_items["notes.txt"].mime_type == "text/plain"
    assert remote_items["remote_spec.md"].mime_type == "text/markdown"
