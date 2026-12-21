"""BDD step definitions for Iteration 8 WS-1 GUI config and state_dir sync."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.state import IngestionState
from notebookbridge.domain.watchlist import WatchlistEntry, WatchlistSourceKind
from notebookbridge.gui import state as gui_state_module
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE_FILE = "../../features/setup_presets/iter8_gui_config_sync.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# --- Scenario 1: Overriding state_dir syncs state and watchlist ---


@scenario(
    _FEATURE_FILE,
    "Overriding state_dir syncs ingestion state and watchlist entries",
)
def test_override_state_dir_syncs_state_and_watchlist() -> None:
    """_sync_override_to_workspace_state delegates to sync_state_dir()."""


@given("a NotebookBridgeUniversalApp initialized with an initial state directory")
def given_app_with_initial_state_dir(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial_ws = tmp_path / "initial_ws"
    initial_state = tmp_path / "initial_state"
    initial_dl = tmp_path / "initial_dl"
    monkeypatch.setattr(
        gui_state_module,
        "resolve_default_storage_roots",
        lambda: (initial_ws, initial_state, initial_dl),
    )
    app = NotebookBridgeUniversalApp(
        headless=True,
        audio_gateway=None,
        audio_download_gateway=None,
        target_gateway=None,
        config_store=AppConfigStore(tmp_path / "config.json"),
    )
    ctx["app"] = app
    ctx["initial_state_dir"] = initial_state.resolve()


@given("a target state directory containing saved ingestion state and watchlist entries")
def given_target_state_dir_with_data(ctx: dict[str, Any], tmp_path: Path) -> None:
    target_dir = tmp_path / "target_state"
    state = IngestionState()
    state.register_source("iter8_src", "hash_iter8", "nlm_iter8")
    AtomicJsonStateRepository(target_dir / "state.json").save(state)

    wl_entry = WatchlistEntry(
        entry_id="wl_iter8",
        target_uri="https://example.com/iter8",
        title="Iter8 Watch",
        notebook_name="default",
        source_kind=WatchlistSourceKind.WEB_PAGE,
    )
    AtomicWatchlistRepository(target_dir / "watchlist.json").upsert_entry(wl_entry)
    ctx["target_state_dir"] = target_dir.resolve()


@when('the user overrides "state_dir" to the target state directory')
def when_override_state_dir_to_target(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.update_config_override("state_dir", str(ctx["target_state_dir"]))


@then("workspace_state.state_dir resolves to the target state directory")
def then_state_dir_matches_target(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert app.workspace_state.state_dir == ctx["target_state_dir"]


@then("workspace_state.ingestion_state contains the target source")
def then_ingestion_state_has_target_source(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert app.workspace_state.ingestion_state.has_source("iter8_src")


@then("workspace_state.watchlist_entries contains the target watchlist entry")
def then_watchlist_has_target_entry(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    ids = [entry.get("entry_id") for entry in app.workspace_state.watchlist_entries]
    assert "wl_iter8" in ids


# --- Scenario 2: Blank or None state_dir override ignored ---


@scenario(
    _FEATURE_FILE,
    "Overriding state_dir with blank whitespace or None keeps current state_dir",
)
def test_override_state_dir_blank_or_none_ignored() -> None:
    """Blank or None state_dir overrides must not redirect state_dir to cwd."""


@when('the user overrides "state_dir" with blank whitespace and then None')
def when_override_state_dir_blank_and_none(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.update_config_override("state_dir", "   ")
    app.update_config_override("state_dir", None)


@then("workspace_state.state_dir remains unchanged at the initial directory")
def then_state_dir_remains_initial(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert app.workspace_state.state_dir == ctx["initial_state_dir"]


# --- Scenario 3: Reset preserves resolved default state_dir ---


@scenario(
    _FEATURE_FILE,
    "Resetting config to defaults preserves the resolved default state_dir",
)
def test_reset_preserves_resolved_default_state_dir() -> None:
    """reset_config_to_defaults() restores platformdirs root instead of legacy path."""


@given("a NotebookBridgeUniversalApp initialized with a resolved storage root")
def given_app_with_resolved_root(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given_app_with_initial_state_dir(ctx, tmp_path, monkeypatch)
    ctx["alt_state_dir"] = (tmp_path / "alt_state").resolve()


@when('the user overrides "state_dir" to a temporary directory and clicks reset')
def when_override_and_reset(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    app.update_config_override("state_dir", str(ctx["alt_state_dir"]))
    assert app.workspace_state.state_dir == ctx["alt_state_dir"]
    app.reset_config_to_defaults()


@then("workspace_state.state_dir returns to the initial resolved default directory")
def then_state_dir_restored_to_resolved_default(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    assert app.workspace_state.state_dir == ctx["initial_state_dir"]


# --- Scenario 4: Directory config_path raises StateError ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore load raises StateError when config_path is a directory",
)
def test_load_directory_path_raises_state_error() -> None:
    """A directory at config_path raises StateError instead of silently defaulting."""


@given("an AppConfigStore pointing at an existing directory")
def given_store_pointing_at_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    dir_path = tmp_path / "config_dir"
    dir_path.mkdir()
    ctx["store"] = AppConfigStore(dir_path)


@when("AppConfigStore load is called")
def when_store_load_called(ctx: dict[str, Any]) -> None:
    store: AppConfigStore = ctx["store"]
    try:
        ctx["loaded"] = store.load()
        ctx["error"] = None
    except StateError as exc:
        ctx["loaded"] = None
        ctx["error"] = exc


@then("a StateError is raised indicating config_path is a directory")
def then_state_error_is_directory(ctx: dict[str, Any]) -> None:
    err: StateError | None = ctx["error"]
    assert isinstance(err, StateError)
    assert "directory" in str(err).lower()


# --- Scenario 5: Deeply nested JSON raises StateError ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore load raises StateError on deeply nested JSON",
)
def test_load_deeply_nested_json_raises_state_error() -> None:
    """Deeply nested JSON triggering RecursionError raises StateError."""


@given("an AppConfigStore with a deeply nested JSON payload exceeding recursion limit")
def given_store_deeply_nested_json(ctx: dict[str, Any], tmp_path: Path) -> None:
    cfg_path = tmp_path / "nested.json"
    depth = 1500
    payload = '{"a":' * depth + "1" + "}" * depth
    cfg_path.write_text(payload, encoding="utf-8")
    ctx["store"] = AppConfigStore(cfg_path)


@then("a StateError is raised for the corrupted config")
def then_state_error_corrupted(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], StateError)


# --- Scenario 6: Non-UTF-8 bytes raise StateError ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore load raises StateError on non-UTF-8 bytes",
)
def test_load_non_utf8_raises_state_error() -> None:
    """Invalid UTF-8 bytes in config.json raise StateError instead of UnicodeDecodeError."""


@given("an AppConfigStore with invalid non-UTF-8 binary content")
def given_store_non_utf8(ctx: dict[str, Any], tmp_path: Path) -> None:
    cfg_path = tmp_path / "binary.json"
    cfg_path.write_bytes(b"\xff\xfe\x80\x81invalid")
    ctx["store"] = AppConfigStore(cfg_path)


# --- Scenario 7: UTF-8 BOM JSON loads cleanly ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore load succeeds for UTF-8 BOM config files",
)
def test_load_utf8_bom_succeeds() -> None:
    """UTF-8 BOM-prefixed config.json loads without JSONDecodeError."""


@given("an AppConfigStore with a UTF-8 BOM prefixed JSON config")
def given_store_utf8_bom(ctx: dict[str, Any], tmp_path: Path) -> None:
    cfg_path = tmp_path / "bom.json"
    content = json.dumps({"profile_name": "bom-user", "theme_mode": "dark"})
    cfg_path.write_bytes(b"\xef\xbb\xbf" + content.encode("utf-8"))
    ctx["store"] = AppConfigStore(cfg_path)


@then("the persisted profile_name and theme_mode are returned")
def then_bom_fields_returned(ctx: dict[str, Any]) -> None:
    assert ctx["error"] is None
    loaded: AppConfig = ctx["loaded"]
    assert loaded.profile_name == "bom-user"
    assert loaded.theme_mode == "dark"


# --- Scenario 8: JSON array root logs warning and falls back ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore load logs a warning and falls back on JSON array root",
)
def test_load_json_array_logs_warning_and_falls_back() -> None:
    """Non-object JSON root preserves fallback contract while logging a warning."""


@given("an AppConfigStore with a JSON array root payload")
def given_store_json_array(ctx: dict[str, Any], tmp_path: Path) -> None:
    cfg_path = tmp_path / "array.json"
    cfg_path.write_text("[1, 2, 3]", encoding="utf-8")
    ctx["store"] = AppConfigStore(cfg_path)


@when("AppConfigStore load is called with warning capture")
def when_store_load_with_caplog(ctx: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    store: AppConfigStore = ctx["store"]
    with caplog.at_level(logging.WARNING, logger="notebookbridge.gui.config"):
        ctx["loaded"] = store.load()
    ctx["warnings"] = [rec.getMessage() for rec in caplog.records if rec.levelno >= logging.WARNING]


@then("a default AppConfig is returned and a warning is logged")
def then_default_returned_and_warning_logged(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["loaded"], AppConfig)
    assert any("non-object JSON root" in msg for msg in ctx["warnings"])


# --- Scenario 9: AppConfig.from_dict rejects non-string secret & enum fields ---


@scenario(
    _FEATURE_FILE,
    "AppConfig from_dict rejects non-string values for secret and enum fields",
)
def test_from_dict_rejects_non_string_secret_and_enum_fields() -> None:
    """Non-string JSON values are never coerced via str() into fake keys or enum strings."""


@given("a config dictionary with non-string gemini_api_key and enum fields")
def given_bad_field_dict(ctx: dict[str, Any]) -> None:
    synthetic_key = "fake_iter8_key"  # pragma: allowlist secret
    ctx["raw"] = {
        "gemini_api_key": [synthetic_key],
        "theme_mode": ["dark"],
        "preferred_browser": {"bad": True},
        "whisper_model_size": True,
    }


@when("AppConfig.from_dict parses the dictionary")
def when_parse_from_dict(ctx: dict[str, Any]) -> None:
    ctx["parsed"] = AppConfig.from_dict(ctx["raw"])


@then("gemini_api_key is empty and enum fields use defaults")
def then_secret_empty_and_enums_default(ctx: dict[str, Any]) -> None:
    cfg: AppConfig = ctx["parsed"]
    assert cfg.gemini_api_key == ""
    assert cfg.theme_mode == "system"
    assert cfg.preferred_browser == "auto"
    assert cfg.whisper_model_size == "base"


# --- Scenario 10: Regular file rejected by are_configured_paths_writable ---


@scenario(
    _FEATURE_FILE,
    "AppConfigStore rejects writable regular file as a configured directory",
)
def test_are_configured_paths_writable_rejects_regular_file() -> None:
    """A writable regular file at workspace_dir must not pass directory writability check."""


@given("an AppConfigStore whose workspace_dir points to an existing regular file")
def given_store_with_file_workspace_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    file_path = tmp_path / "not_a_dir.txt"
    file_path.write_text("file", encoding="utf-8")
    store = AppConfigStore(tmp_path / "config.json")
    store.save(
        AppConfig(
            workspace_dir=str(file_path),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "downloads"),
        )
    )
    ctx["store"] = store


@when("are_configured_paths_writable is called")
def when_check_writable(ctx: dict[str, Any]) -> None:
    store: AppConfigStore = ctx["store"]
    ctx["writable"] = store.are_configured_paths_writable()


@then("it returns False")
def then_writable_is_false(ctx: dict[str, Any]) -> None:
    assert ctx["writable"] is False
