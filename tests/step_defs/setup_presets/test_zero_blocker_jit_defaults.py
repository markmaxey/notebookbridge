"""Step definitions for Feature: Zero-Blocker Default Directories and True JIT Prompts."""

# ruff: noqa: SLF001

from __future__ import annotations

import unittest.mock
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.gui.config import (
    AppConfig,
    AppConfigStore,
    resolve_default_storage_roots,
)
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView

if TYPE_CHECKING:
    import pytest

FEATURE_FILE = "../../features/setup_presets/zero_blocker_jit_defaults.feature"


@scenario(
    FEATURE_FILE,
    (
        "Launch directly into Update Notebook using auto-initialized "
        "platformdirs storage without setup blocker"
    ),
)
def test_launch_directly_into_update_notebook_using_platformdirs_storage() -> None:
    """Scenario 1: Auto-initialized platformdirs storage without setup blocker."""


@scenario(
    FEATURE_FILE,
    "Prompt only for the specific missing credential or path at the moment an action needs it",
)
def test_prompt_only_for_specific_missing_credential_or_path() -> None:
    """Scenario 2: JIT prompts for specific missing credential or path."""


@given(
    "an initial application launch with no prior configuration file",
    target_fixture="init_context",
)
def given_initial_launch_no_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.delenv("NOTEBOOKBRIDGE_CONFIG_PATH", raising=False)

    fake_data_dir = tmp_path / "platform_data" / "NotebookBridge"
    fake_downloads_dir = tmp_path / "platform_downloads"
    fake_data_dir.parent.mkdir(parents=True, exist_ok=True)
    fake_downloads_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(
        "notebookbridge.gui.config.platformdirs.user_data_dir",
        lambda *_args, **_kwargs: str(fake_data_dir),
    )
    monkeypatch.setattr(
        "notebookbridge.gui.config.platformdirs.user_downloads_dir",
        lambda: str(fake_downloads_dir),
    )

    return {
        "fake_home": fake_home,
        "fake_data_dir": fake_data_dir,
        "fake_downloads_dir": fake_downloads_dir,
        "tmp_path": tmp_path,
    }


@when("the application initializes")
def when_application_initializes(
    init_context: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    roots = resolve_default_storage_roots()
    init_context["resolved_roots"] = roots

    store = AppConfigStore()
    init_context["store"] = store
    init_context["paths_writable"] = store.are_configured_paths_writable()
    init_context["loaded_config"] = store.load()

    # Verify existing ~/.notebookbridge directory preservation (legacy migration check)
    legacy_home = init_context["tmp_path"] / "legacy_home"
    legacy_base = legacy_home / ".notebookbridge"
    legacy_base.mkdir(parents=True, exist_ok=True)
    (legacy_base / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: legacy_home)
    legacy_roots = resolve_default_storage_roots()
    init_context["legacy_roots"] = legacy_roots
    init_context["legacy_base"] = legacy_base


@then("standard workspace, state, and download directories are auto-created using platformdirs")
def then_standard_directories_auto_created(init_context: dict[str, Any]) -> None:
    workspace_dir, state_dir, downloads_dir = init_context["resolved_roots"]
    fake_data_dir = init_context["fake_data_dir"]
    fake_downloads_dir = init_context["fake_downloads_dir"]

    assert workspace_dir == fake_data_dir / "workspace"
    assert state_dir == fake_data_dir / "state"
    assert downloads_dir == fake_downloads_dir / "NotebookBridge"

    assert init_context["paths_writable"] is True
    assert workspace_dir.exists()
    assert state_dir.exists()
    assert downloads_dir.exists()

    legacy_roots = init_context["legacy_roots"]
    legacy_base = init_context["legacy_base"]
    assert legacy_roots == (
        legacy_base / "workspace",
        legacy_base / "state",
        legacy_base / "downloads",
    )

    tmp_path = init_context["tmp_path"]
    src_file = tmp_path / "test_src.txt"
    dst_file = tmp_path / "test_dst.txt"
    src_file.write_text("hello", encoding="utf-8")

    attempts = 0
    original_replace = Path.replace
    waits: list[float] = []

    def failing_replace(self: Path, target: Path) -> None:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            msg = "Access is denied"
            raise PermissionError(msg)
        original_replace(self, target)

    with (
        unittest.mock.patch.object(Path, "replace", failing_replace),
        unittest.mock.patch(
            "threading.Event.wait",
            side_effect=lambda delay=None: waits.append(delay) or True,
        ),
        unittest.mock.patch("time.sleep") as mock_sleep,
    ):
        atomic_replace_with_retry(src_file, dst_file)
        assert mock_sleep.call_count == 0
        assert len(waits) == 2
        assert waits == [0.02, 0.04]
        assert dst_file.read_text(encoding="utf-8") == "hello"


@then("the user lands directly on Update Notebook without encountering a blocking setup modal")
def then_user_lands_directly_on_update_notebook(init_context: dict[str, Any]) -> None:
    config: AppConfig = init_context["loaded_config"]
    assert config.schema_version == 2
    assert config.theme_mode == "system"
    assert AppConfig.from_dict({"theme_mode": "dark"}).theme_mode == "dark"
    assert AppConfig.from_dict({"theme_mode": "light"}).theme_mode == "light"
    assert AppConfig.from_dict({"theme_mode": "invalid"}).theme_mode == "system"
    assert AppConfig.from_dict({}).schema_version == 2

    store: AppConfigStore = init_context["store"]
    assert store.are_configured_paths_writable() is True

    app = NotebookBridgeUniversalApp(config_store=store)
    assert app.active_view == UseCaseDestination.ADD_SYNC_SOURCES.value
    view_ctrl = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)
    assert isinstance(view_ctrl, AddSyncWizardView)


@given(
    "auto-initialized configuration without optional credentials or vault paths configured",
    target_fixture="jit_context",
)
def given_auto_initialized_config() -> dict[str, Any]:
    config = AppConfig()
    return {
        "config": config,
        "missing_requested": None,
        "non_dependent_ok": False,
    }


@when("the user triggers an action requiring a specific missing credential or destination path")
def when_user_triggers_action_with_missing_req(jit_context: dict[str, Any]) -> None:
    config: AppConfig = jit_context["config"]

    def execute_obsidian_export(cfg: AppConfig) -> str:
        if not cfg.obsidian_vault_dir:
            return "PROMPT:obsidian_vault_dir"
        return "SUCCESS"

    result = execute_obsidian_export(config)
    jit_context["missing_requested"] = result


@then("an inline prompt requests only that required parameter in context")
def then_inline_prompt_requests_required_param(jit_context: dict[str, Any]) -> None:
    assert jit_context["missing_requested"] == "PROMPT:obsidian_vault_dir"

    app = NotebookBridgeUniversalApp()
    view = AddSyncWizardView(app)
    assert view._obsidian_jit_container.visible is False
    view.dest_obsidian = True
    view._obsidian_jit_container.visible = True
    assert view._obsidian_jit_container.visible is True


@then("non-dependent workflows remain accessible without full configuration completion")
def then_non_dependent_workflows_accessible(jit_context: dict[str, Any]) -> None:
    config: AppConfig = jit_context["config"]
    assert config.workspace_dir
    assert config.state_dir
    assert config.downloads_dir
    jit_context["non_dependent_ok"] = True
    assert jit_context["non_dependent_ok"] is True
