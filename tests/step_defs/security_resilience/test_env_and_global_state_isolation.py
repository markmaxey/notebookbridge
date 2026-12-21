"""BDD tests for process-level environment and global-state isolation."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui import universal_app
from notebookbridge.services.browser_runtime import BrowserRuntimeResolver
from tests import conftest as tests_conftest

_FEATURE = "../../features/security_resilience/env_and_global_state_isolation.feature"
_REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def iso_ctx(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path}


@scenario(
    _FEATURE,
    "PLAYWRIGHT_BROWSERS_PATH is restored after resolve_browsers_dir mutation",
)
def test_playwright_browsers_path_restored_after_resolve() -> None:
    pass


@scenario(
    _FEATURE,
    "install_playwright_chromium passes an isolated environment copy to the command runner",
)
def test_install_playwright_chromium_isolated_env_copy() -> None:
    pass


@scenario(
    _FEATURE,
    "run_universal_app restores FLET_FORCE_WEB_SERVER on success and failure",
)
def test_run_universal_app_restores_flet_force_web_server() -> None:
    pass


@scenario(
    _FEATURE,
    "should_fallback_to_web_gui honors injected env without reading or mutating os.environ",
)
def test_should_fallback_to_web_gui_uses_injected_env() -> None:
    pass


@scenario(
    _FEATURE,
    "Production package avoids un-scoped cwd, putenv, unsetenv, and root logging handlers",
)
def test_production_package_avoids_global_mutation_calls() -> None:
    pass


# --- Scenario 1: PLAYWRIGHT_BROWSERS_PATH restoration ---


@given("an initial PLAYWRIGHT_BROWSERS_PATH state outside any _MEIPASS folder")
def given_initial_pw_browsers_path(
    iso_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path: Path = iso_ctx["tmp_path"]
    cache_root = tmp_path / "managed_cache"
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime.platformdirs.user_cache_dir",
        lambda _app: str(cache_root),
    )
    iso_ctx["sentinel"] = str(tmp_path / "original_pw_cache")
    iso_ctx["cache_root"] = cache_root


@when("the conftest isolation fixture wraps a resolve_browsers_dir call")
def when_conftest_wraps_resolve(iso_ctx: dict[str, Any]) -> None:
    fixture_fn = tests_conftest._isolate_playwright_browsers_path.__wrapped__  # noqa: SLF001

    # Case A: previously unset — resolve_browsers_dir must NOT globally mutate os.environ
    os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    gen_unset = fixture_fn()
    next(gen_unset)
    resolved_dir = BrowserRuntimeResolver(platform_name="linux").resolve_browsers_dir()
    mutated_unset = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    with pytest.raises(StopIteration):
        next(gen_unset)
    after_unset = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")

    # Case B: previously set to a sentinel value
    sentinel = iso_ctx["sentinel"]
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = sentinel
    gen_set = fixture_fn()
    next(gen_set)
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(iso_ctx["cache_root"] / "leaked")
    with pytest.raises(StopIteration):
        next(gen_set)
    after_set = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")

    iso_ctx["resolved_dir"] = str(resolved_dir)
    iso_ctx["mutated_unset"] = mutated_unset
    iso_ctx["after_unset"] = after_unset
    iso_ctx["after_set"] = after_set


@then("PLAYWRIGHT_BROWSERS_PATH matches its original state after teardown")
def then_pw_browsers_path_restored(iso_ctx: dict[str, Any]) -> None:
    assert iso_ctx["resolved_dir"].endswith("ms-playwright")
    assert iso_ctx["mutated_unset"] is None
    assert iso_ctx["after_unset"] is None
    assert iso_ctx["after_set"] == iso_ctx["sentinel"]


# --- Scenario 2: install_playwright_chromium isolated env copy ---


@given("a BrowserRuntimeResolver with a pinned PLAYWRIGHT_BROWSERS_PATH outside _MEIPASS")
def given_pinned_pw_browsers_path(iso_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pinned_dir = iso_ctx["tmp_path"] / "pinned_pw"
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(pinned_dir))
    iso_ctx["pinned_dir"] = pinned_dir


@when("install_playwright_chromium invokes a command runner that mutates its env argument")
def when_install_runner_mutates_env(iso_ctx: dict[str, Any]) -> None:  # noqa: ARG001
    def _mutating_runner(_cmd: list[str], env: dict[str, str]) -> int:
        env["PLAYWRIGHT_BROWSERS_PATH"] = "/tmp/polluted_by_runner"  # noqa: S108
        env["NOTEBOOKBRIDGE_POLLUTED_KEY"] = "leak"
        return 0

    resolver = BrowserRuntimeResolver(platform_name="linux", command_runner=_mutating_runner)
    resolver.install_playwright_chromium()


@then("os.environ retains the pinned PLAYWRIGHT_BROWSERS_PATH unchanged")
def then_os_environ_retains_pinned(iso_ctx: dict[str, Any]) -> None:
    assert os.environ.get("PLAYWRIGHT_BROWSERS_PATH") == str(iso_ctx["pinned_dir"])
    assert "NOTEBOOKBRIDGE_POLLUTED_KEY" not in os.environ


# --- Scenario 3: run_universal_app restores FLET_FORCE_WEB_SERVER ---


@given("a stubbed Flet runner and a headless web launch without open_browser")
def given_stubbed_flet_runner(iso_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(universal_app, "build_web_session_entrypoint", lambda _ff: lambda _p: None)
    iso_ctx["seen_in_runner"] = []


@when("run_universal_app executes both normally and while raising RuntimeError")
def when_run_universal_app_executes(
    iso_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str | None] = iso_ctx["seen_in_runner"]

    def _ok_run(*_args: Any, **_kwargs: Any) -> None:
        seen.append(os.environ.get("FLET_FORCE_WEB_SERVER"))

    def _boom_run(*_args: Any, **_kwargs: Any) -> None:
        seen.append(os.environ.get("FLET_FORCE_WEB_SERVER"))
        msg = "boom"
        raise RuntimeError(msg)

    # Subcase 1: previously unset, normal return
    monkeypatch.delenv("FLET_FORCE_WEB_SERVER", raising=False)
    monkeypatch.setattr(universal_app.ft_app, "run", _ok_run)
    universal_app.run_universal_app(desktop=True, web=True, open_browser=False)
    iso_ctx["after_unset_ok"] = os.environ.get("FLET_FORCE_WEB_SERVER")

    # Subcase 2: previously set, raises RuntimeError
    monkeypatch.setenv("FLET_FORCE_WEB_SERVER", "0")
    monkeypatch.setattr(universal_app.ft_app, "run", _boom_run)
    with pytest.raises(RuntimeError, match="boom"):
        universal_app.run_universal_app(desktop=True, web=True, open_browser=False)
    iso_ctx["after_set_err"] = os.environ.get("FLET_FORCE_WEB_SERVER")


@then("FLET_FORCE_WEB_SERVER is restored to its prior value or removed")
def then_flet_force_web_server_restored(iso_ctx: dict[str, Any]) -> None:
    assert iso_ctx["seen_in_runner"] == ["1", "1"]
    assert iso_ctx["after_unset_ok"] is None
    assert iso_ctx["after_set_err"] == "0"


# --- Scenario 4: should_fallback_to_web_gui env injection ---


@given("an empty injected env mapping on Linux and a populated DISPLAY in os.environ")
def given_injected_env_and_display(
    iso_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DISPLAY", ":99")
    iso_ctx["snapshot"] = dict(os.environ)


@when("should_fallback_to_web_gui is evaluated with the injected env")
def when_should_fallback_evaluated(iso_ctx: dict[str, Any]) -> None:
    iso_ctx["result"] = universal_app.should_fallback_to_web_gui(
        env={},
        platform_name="linux",
    )


@then("it returns True and leaves os.environ unmodified")
def then_fallback_true_and_env_unchanged(iso_ctx: dict[str, Any]) -> None:
    assert iso_ctx["result"] is True
    assert dict(os.environ) == iso_ctx["snapshot"]


# --- Scenario 5: static AST scan for global mutation calls ---


@given("all Python modules under src/notebookbridge")
def given_all_src_modules(iso_ctx: dict[str, Any]) -> None:
    src_root = _REPO_ROOT / "src" / "notebookbridge"
    iso_ctx["py_files"] = sorted(src_root.rglob("*.py"))


@when("they are scanned for os.chdir, os.putenv, os.unsetenv, and logging addHandler calls")
def when_scanned_for_global_mutations(iso_ctx: dict[str, Any]) -> None:
    forbidden_os = {"chdir", "putenv", "unsetenv"}
    violations: list[str] = []
    for path in iso_ctx["py_files"]:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute):
                if (
                    isinstance(func.value, ast.Name)
                    and func.value.id == "os"
                    and func.attr in forbidden_os
                ):
                    violations.append(f"{path}:{node.lineno}: os.{func.attr}")
                elif func.attr in {"addHandler", "basicConfig"}:
                    violations.append(f"{path}:{node.lineno}: .{func.attr}")
    iso_ctx["violations"] = violations


@then("no un-scoped process-global mutation calls exist")
def then_no_global_mutation_calls(iso_ctx: dict[str, Any]) -> None:
    assert iso_ctx["violations"] == [], f"Unexpected global mutations: {iso_ctx['violations']}"
