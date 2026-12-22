"""Iteration 6 WS-2 BDD step definitions for config, env-var, schema, preset, and state matrix."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import platformdirs
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.exceptions import StateError, ValidationError
from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.config import (
    AppConfig,
    AppConfigStore,
    default_config_path,
    resolve_default_storage_roots,
)
from notebookbridge.gui.state import FriendlyErrorTranslator, GuiWorkspaceState
from notebookbridge.presets.library import PresetLibrary
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine

FEATURE = "../../features/setup_presets/iter6_config_env_schema_matrix.feature"


@scenario(
    FEATURE,
    "NOTEBOOKBRIDGE_CONFIG_PATH overrides platformdirs while blank and whitespace fall back",
)
def test_config_path_env_precedence() -> None:
    """Verify NOTEBOOKBRIDGE_CONFIG_PATH precedence and whitespace handling."""


@scenario(
    FEATURE,
    "Legacy ~/.notebookbridge takes precedence over platformdirs when marker exists",
)
def test_legacy_dir_precedence() -> None:
    """Verify legacy ~/.notebookbridge detection over platformdirs."""


@scenario(
    FEATURE,
    "AppConfig.from_dict migrates and sanitizes the full schema_version matrix",
)
def test_schema_version_matrix() -> None:
    """Verify schema_version handling across valid, edge, and invalid values."""


@scenario(
    FEATURE,
    "AppConfig.from_dict sanitizes None, wrong-typed, whitespace, and unknown extra keys",
)
def test_app_config_field_sanitization() -> None:
    """Verify AppConfig.from_dict handles malformed field types safely."""


@scenario(
    FEATURE,
    "AppConfigStore handles corrupt JSON, non-dict JSON, atomic save, and non-destructive reset",
)
def test_app_config_store_matrix() -> None:
    """Verify AppConfigStore error handling, atomicity, and reset semantics."""


@scenario(
    FEATURE,
    "PresetLibrary rejects corrupt JSON, non-string names, and path-traversal names",
)
def test_preset_library_validation() -> None:
    """Verify PresetLibrary rejects corrupt and unsafe preset names."""


@scenario(
    FEATURE,
    "PresetLibrary isolates nested mutations and exports JSON atomically",
)
def test_preset_library_isolation_and_atomic_export() -> None:
    """Verify PresetLibrary deep-copy isolation and atomic export."""


@scenario(
    FEATURE,
    "ResourceRecommendationEngine handles NaN, Infinity, out-of-range scores, "
    "and malformed candidates",
)
def test_recommender_boundary_matrix() -> None:
    """Verify ResourceRecommendationEngine handles non-finite scores and malformed entries."""


@scenario(
    FEATURE,
    "GuiWorkspaceState isolates mutable state across instances and notebooks",
)
def test_gui_workspace_state_isolation() -> None:
    """Verify GuiWorkspaceState instance and notebook isolation."""


@scenario(
    FEATURE,
    "FriendlyErrorTranslator sanitizes PII and marker tags from exception reports",
)
def test_friendly_error_translator_sanitization() -> None:
    """Verify FriendlyErrorTranslator scrubs PII and status tags."""


@given("an isolated fake home directory and platformdirs root", target_fixture="ctx")
def given_isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    fake_data = tmp_path / "platform_data"
    fake_downloads = tmp_path / "platform_downloads"
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda _app: str(fake_data))
    monkeypatch.setattr(platformdirs, "user_downloads_dir", lambda: str(fake_downloads))
    monkeypatch.delenv("NOTEBOOKBRIDGE_CONFIG_PATH", raising=False)
    return {
        "fake_home": fake_home,
        "fake_data": fake_data,
        "fake_downloads": fake_downloads,
        "monkeypatch": monkeypatch,
        "explicit": tmp_path / "override" / "custom.json",
    }


@when(
    "default_config_path is evaluated with explicit, empty, and whitespace "
    "NOTEBOOKBRIDGE_CONFIG_PATH values"
)
def when_eval_config_path_env(ctx: dict[str, Any]) -> None:
    mp: pytest.MonkeyPatch = ctx["monkeypatch"]
    mp.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(ctx["explicit"]))
    ctx["res_explicit"] = default_config_path()

    mp.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", "")
    ctx["res_empty"] = default_config_path()

    mp.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", "   \t  ")
    ctx["res_whitespace"] = default_config_path()


@then("explicit env var wins and empty or whitespace values fall back to platformdirs")
def then_verify_env_precedence(ctx: dict[str, Any]) -> None:
    expected_default = (ctx["fake_data"] / "config.json").resolve()
    assert ctx["res_explicit"] == ctx["explicit"].resolve()
    assert ctx["res_empty"] == expected_default
    assert ctx["res_whitespace"] == expected_default


@given("an isolated fake home directory containing a legacy config marker", target_fixture="ctx")
def given_legacy_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    fake_home = tmp_path / "legacy_home"
    legacy_dir = fake_home / ".notebookbridge"
    legacy_dir.mkdir(parents=True)
    (legacy_dir / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda _app: str(tmp_path / "pdata"))
    monkeypatch.setattr(platformdirs, "user_downloads_dir", lambda: str(tmp_path / "pdl"))
    monkeypatch.delenv("NOTEBOOKBRIDGE_CONFIG_PATH", raising=False)
    return {"legacy_dir": legacy_dir}


@when("default_config_path and resolve_default_storage_roots are evaluated without env override")
def when_eval_legacy_roots(ctx: dict[str, Any]) -> None:
    ctx["cfg_path"] = default_config_path()
    ctx["roots"] = resolve_default_storage_roots()


@then("both resolve under the legacy ~/.notebookbridge directory")
def then_legacy_resolved(ctx: dict[str, Any]) -> None:
    legacy = ctx["legacy_dir"]
    ws, st, dl = ctx["roots"]
    assert ctx["cfg_path"] == (legacy / "config.json").resolve()
    assert ws == legacy / "workspace"
    assert st == legacy / "state"
    assert dl == legacy / "downloads"


@given(
    "a matrix of schema_version values including older, newer, null, bool, "
    "negative, float, NaN, and Infinity",
    target_fixture="ctx",
)
def given_schema_matrix() -> dict[str, Any]:
    cases: list[tuple[dict[str, Any], int]] = [
        ({"schema_version": 1}, 1),
        ({"schema_version": 2}, 2),
        ({"schema_version": 99}, 99),
        ({"schema_version": " 3 "}, 3),
        ({}, 2),
        ({"schema_version": None}, 2),
        ({"schema_version": True}, 2),
        ({"schema_version": False}, 2),
        ({"schema_version": 0}, 2),
        ({"schema_version": -5}, 2),
        ({"schema_version": "-2"}, 2),
        ({"schema_version": "abc"}, 2),
        ({"schema_version": 2.9}, 2),
        ({"schema_version": float("nan")}, 2),
        ({"schema_version": float("inf")}, 2),
        ({"schema_version": float("-inf")}, 2),
        ({"schema_version": [1]}, 2),
    ]
    return {"cases": cases, "results": []}


@when("AppConfig.from_dict parses each entry")
def when_parse_schema_matrix(ctx: dict[str, Any]) -> None:
    ctx["results"] = [
        (AppConfig.from_dict(payload).schema_version, expected)
        for payload, expected in ctx["cases"]
    ]


@then(
    "valid positive integer and numeric-string versions are preserved "
    "and invalid versions fall back to 2"
)
def then_schema_matrix_ok(ctx: dict[str, Any]) -> None:
    for actual, expected in ctx["results"]:
        assert actual == expected


@given(
    "an AppConfig dict with None strings, wrong-typed dirs, whitespace dirs, "
    "invalid enums, and extra keys",
    target_fixture="ctx",
)
def given_malformed_config_dict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda _app: str(tmp_path / "data"))
    monkeypatch.setattr(platformdirs, "user_downloads_dir", lambda: str(tmp_path / "dl"))
    return {
        "payload": {
            "profile_name": None,
            "obsidian_vault_dir": ["bad"],
            "cloud_backup_dir": 123,
            "target_endpoint": None,
            "primary_email": {"a": 1},
            "workspace_dir": "   ",
            "state_dir": ["not-a-path"],
            "downloads_dir": 456,
            "theme_mode": "neon",
            "preferred_browser": "lynx",
            "whisper_model_size": "giant",
            "gemini_api_key": None,
            "unknown_legacy_flag": True,
        },
        "data_root": tmp_path / "data",
        "dl_root": tmp_path / "dl",
    }


@when("AppConfig.from_dict constructs the config")
def when_build_malformed_config(ctx: dict[str, Any]) -> None:
    ctx["config"] = AppConfig.from_dict(ctx["payload"])


@then(
    "string fields avoid literal None, dir fields fall back to defaults, "
    "invalid enums normalize, and extra keys are ignored"
)
def then_malformed_config_sanitized(ctx: dict[str, Any]) -> None:
    cfg: AppConfig = ctx["config"]
    assert cfg.profile_name == ""
    assert cfg.obsidian_vault_dir == ""
    assert cfg.cloud_backup_dir == ""
    assert cfg.target_endpoint == ""
    assert cfg.primary_email == ""
    assert cfg.gemini_api_key == ""
    assert cfg.workspace_dir == str(ctx["data_root"] / "workspace")
    assert cfg.state_dir == str(ctx["data_root"] / "state")
    assert cfg.downloads_dir == str(ctx["dl_root"] / "NotebookBridge")
    assert cfg.theme_mode == "system"
    assert cfg.preferred_browser == "auto"
    assert cfg.whisper_model_size == "base"
    assert "unknown_legacy_flag" not in cfg.to_dict()


@given("an isolated AppConfigStore backed by a temporary directory", target_fixture="ctx")
def given_config_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(platformdirs, "user_data_dir", lambda _app: str(tmp_path / "data"))
    monkeypatch.setattr(platformdirs, "user_downloads_dir", lambda: str(tmp_path / "dl"))
    cfg_path = tmp_path / "cfg" / "config.json"
    return {"store": AppConfigStore(cfg_path), "cfg_path": cfg_path, "tmp_path": tmp_path}


@when("corrupt JSON, non-dict JSON, round-trip save, and reset_non_destructive are exercised")
def when_exercise_config_store(ctx: dict[str, Any]) -> None:
    store: AppConfigStore = ctx["store"]
    cfg_path: Path = ctx["cfg_path"]
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    cfg_path.write_text("{bad json", encoding="utf-8")
    with pytest.raises(StateError):
        store.load()
    ctx["corrupt_raised"] = True

    non_dict_results = []
    for raw in ("[]", '"hello"', "42", "null"):
        cfg_path.write_text(raw, encoding="utf-8")
        non_dict_results.append(store.load().schema_version)
    ctx["non_dict_results"] = non_dict_results

    saved_cfg = AppConfig(
        schema_version=3,
        profile_name="Research",
        workspace_dir=str(ctx["tmp_path"] / "ws"),
        state_dir=str(ctx["tmp_path"] / "st"),
        downloads_dir=str(ctx["tmp_path"] / "downloads"),
        target_endpoint="https://example.invalid/api",
        primary_email="ops@example.invalid",
        theme_mode="dark",
        gemini_api_key="synthetic-key",  # pragma: allowlist secret
    )
    store.save(saved_cfg)
    ctx["tmp_leftovers"] = list(cfg_path.parent.glob("*.tmp.*"))
    ctx["loaded_after_save"] = store.load()
    ctx["reset_cfg"] = store.reset_non_destructive()


@then(
    "corrupt JSON raises StateError, non-dict JSON returns defaults, "
    "atomic save leaves no temp files, and reset preserves directories"
)
def then_config_store_ok(ctx: dict[str, Any]) -> None:
    assert ctx["corrupt_raised"] is True
    assert ctx["non_dict_results"] == [2, 2, 2, 2]
    assert ctx["tmp_leftovers"] == []
    assert ctx["loaded_after_save"].profile_name == "Research"
    reset: AppConfig = ctx["reset_cfg"]
    assert reset.profile_name == ""
    assert reset.target_endpoint == ""
    assert reset.primary_email == ""
    assert reset.gemini_api_key == ""
    assert reset.schema_version == 3
    assert reset.theme_mode == "dark"
    assert reset.workspace_dir == str(ctx["tmp_path"] / "ws")
    assert reset.state_dir == str(ctx["tmp_path"] / "st")
    assert reset.downloads_dir == str(ctx["tmp_path"] / "downloads")


@given("a fresh PresetLibrary and temporary preset directory", target_fixture="ctx")
def given_preset_library(tmp_path: Path) -> dict[str, Any]:
    return {"lib": PresetLibrary(), "dir": tmp_path / "presets"}


@when(
    "importing corrupt JSON, non-object JSON, non-string names, "
    "whitespace names, and path-traversal names"
)
def when_import_bad_presets(ctx: dict[str, Any]) -> None:
    lib: PresetLibrary = ctx["lib"]
    pdir: Path = ctx["dir"]
    pdir.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    cases = {
        "corrupt.json": "{not-json",
        "list.json": "[1, 2, 3]",
        "int_name.json": json.dumps({"name": 123}),
        "list_name.json": json.dumps({"name": ["bad"]}),
        "bool_name.json": json.dumps({"name": True}),
        "blank_name.json": json.dumps({"name": "   "}),
        "trav_unix.json": json.dumps({"name": "../../evil"}),
        "trav_win.json": json.dumps({"name": "..\\evil"}),
        "dotdot.json": json.dumps({"name": ".."}),
        "null_byte.json": json.dumps({"name": "bad\x00name"}),
    }
    for filename, content in cases.items():
        path = pdir / filename
        path.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match=r".+"):
            lib.import_preset_json(path)
        failures.append(filename)

    for bad_name in ("../escape", "a/b", "a\\b", "   ", ""):
        with pytest.raises(ValueError, match=r"Preset name"):
            lib.register_preset(bad_name, {"description": "bad"})

    valid_path = pdir / "fallback_stem.json"
    valid_path.write_text(json.dumps({"description": "ok"}), encoding="utf-8")
    ctx["imported_valid"] = lib.import_preset_json(valid_path)
    ctx["failures"] = failures


@then("invalid presets raise ValueError and valid names round-trip cleanly")
def then_bad_presets_rejected(ctx: dict[str, Any]) -> None:
    assert len(ctx["failures"]) == 10
    assert ctx["imported_valid"]["name"] == "fallback_stem"
    assert "fallback_stem" in ctx["lib"].list_presets()


@given("a PresetLibrary with a custom preset containing nested mutable data", target_fixture="ctx")
def given_nested_preset(tmp_path: Path) -> dict[str, Any]:
    lib = PresetLibrary()
    original = {"description": "Nested", "tags": ["a", "b"], "opts": {"k": 1}}
    lib.register_preset("nested_custom", original)
    return {"lib": lib, "original": original, "out": tmp_path / "exp" / "nested.json"}


@when("the caller mutates input and retrieved dicts and exports the preset to disk")
def when_mutate_and_export_preset(ctx: dict[str, Any]) -> None:
    ctx["original"]["tags"].append("mutated_input")
    ctx["original"]["opts"]["k"] = 999
    fetched = ctx["lib"].get_preset("nested_custom")
    fetched["tags"].append("mutated_fetched")
    fetched["opts"]["k"] = -1
    exported = ctx["lib"].export_preset_json("nested_custom", ctx["out"])
    ctx["exported"] = exported
    ctx["leftovers"] = list(exported.parent.glob("*.tmp.*"))


@then("internal library state remains unchanged and export leaves no temporary files")
def then_preset_isolated(ctx: dict[str, Any]) -> None:
    clean = ctx["lib"].get_preset("nested_custom")
    assert clean["tags"] == ["a", "b"]
    assert clean["opts"] == {"k": 1}
    assert ctx["leftovers"] == []
    assert json.loads(ctx["exported"].read_text(encoding="utf-8"))["tags"] == ["a", "b"]


@given(
    "a ResourceRecommendationEngine with a search adapter returning non-finite scores "
    "and malformed items",
    target_fixture="ctx",
)
def given_recommender_matrix() -> dict[str, Any]:
    candidates: list[Any] = [
        None,
        "not-a-dict",
        {"url": 12345, "title": "Bad URL type"},
        {
            "url": "https://example.org/nan-irrelevant",
            "title": "Unrelated Cooking Recipe",
            "snippet": "Butter and flour pasta.",
            "relevance_score": float("nan"),
        },
        {
            "url": "https://example.org/inf-irrelevant",
            "title": "Gardening Guide",
            "snippet": "Planting tomatoes in spring.",
            "relevance_score": float("inf"),
        },
        {
            "url": "https://example.org/neginf-quantum",
            "title": "Quantum Computing Basics",
            "snippet": "Quantum qubits computing algorithms.",
            "relevance_score": float("-inf"),
        },
        {
            "url": "https://example.org/over-one",
            "title": "Quantum Qubits",
            "snippet": "Superposition in quantum computing.",
            "relevance_score": 2.5,
        },
        {
            "url": "https://example.org/below-zero",
            "title": "Quantum",
            "snippet": "Negative score item.",
            "relevance_score": -0.5,
        },
        {
            "url": "https://example.org/non-str-fields",
            "title": None,
            "snippet": 999,
            "relevance_score": 0.9,
        },
    ]
    engine = ResourceRecommendationEngine(search_adapter=lambda _q: candidates)
    return {"engine": engine}


@when("recommend_resources runs with a similarity threshold")
def when_run_recommender(ctx: dict[str, Any]) -> None:
    ctx["recs"] = ctx["engine"].recommend_resources(
        "quantum computing",
        "qubits algorithms",
        max_results=10,
        similarity_threshold=0.65,
    )
    ctx["zero_recs"] = ctx["engine"].recommend_resources("quantum", "qubits", max_results=0)


@then(
    "NaN and Infinity scores fall back cleanly, out-of-range scores clamp to unit interval, "
    "and malformed items do not crash"
)
def then_recommender_ok(ctx: dict[str, Any]) -> None:
    urls = {r.url: r for r in ctx["recs"]}
    assert "https://example.org/nan-irrelevant" not in urls
    assert "https://example.org/inf-irrelevant" not in urls
    assert "https://example.org/below-zero" not in urls
    assert urls["https://example.org/over-one"].relevance_score == 1.0
    assert urls["https://example.org/over-one"].auto_approved is True
    assert urls["https://example.org/non-str-fields"].title == "https://example.org/non-str-fields"
    assert urls["https://example.org/non-str-fields"].snippet == ""
    assert all(math.isfinite(r.relevance_score) for r in ctx["recs"])
    assert ctx["zero_recs"] == []


@given("two fresh GuiWorkspaceState instances in isolated temp directories", target_fixture="ctx")
def given_two_gui_states(tmp_path: Path) -> dict[str, Any]:
    s1 = GuiWorkspaceState(state_dir=tmp_path / "s1", downloads_dir=tmp_path / "d1")
    s2 = GuiWorkspaceState(state_dir=tmp_path / "s2", downloads_dir=tmp_path / "d2")
    return {"s1": s1, "s2": s2, "tmp_path": tmp_path}


@when("mutable containers, notebooks, candidates, and state directories are updated")
def when_mutate_gui_states(ctx: dict[str, Any]) -> None:
    s1: GuiWorkspaceState = ctx["s1"]
    s1.active_subtabs["Settings & Tools"] = 3
    s1.wizard_state.current_step = 2
    s1.watchlist_entries.append({"entry_id": "w1"})
    input_item = {"id": "c1", "url": "https://example.org/1", "title": "One"}
    ctx["added1"] = s1.merge_candidates([input_item])
    ctx["added2"] = s1.merge_candidates([{"id": "c1", "url": "https://example.org/1"}])
    input_item["title"] = "Mutated Input"

    s1.switch_notebook("Second Notebook")
    s1.candidate_sources.append({"id": "c2", "title": "NB2 Only"})
    s1.switch_notebook("")

    other_dir = ctx["tmp_path"] / "s3"
    other_dir.mkdir()
    st = IngestionState()
    st.register_source("src_1", ContentHash.from_payload("abc"), "nb_1")
    AtomicJsonStateRepository(other_dir / "state.json").save(st)
    s1.sync_state_dir(other_dir)


@then(
    "instances do not leak mutations and candidate merges deduplicate without mutating input dicts"
)
def then_gui_states_isolated(ctx: dict[str, Any]) -> None:
    s1: GuiWorkspaceState = ctx["s1"]
    s2: GuiWorkspaceState = ctx["s2"]
    assert s2.active_subtabs["Settings & Tools"] == 0
    assert s2.wizard_state.current_step == 1
    assert s2.watchlist_entries == []
    assert ctx["added1"] == 1
    assert ctx["added2"] == 0
    assert s1.candidate_sources[0]["title"] == "One"
    assert len(s1.candidate_sources) == 1
    assert "src_1" in s1.ingestion_state.sources


@given(
    "an exception containing an email address, path, and status marker tags",
    target_fixture="ctx",
)
def given_pii_exception() -> dict[str, Any]:
    exc = ValidationError("[OK] Invalid config for alice@example.org (Deferred)")
    return {"exc": exc}


@when("FriendlyErrorTranslator translates the exception")
def when_translate_error(ctx: dict[str, Any]) -> None:
    ctx["report"] = FriendlyErrorTranslator.translate(ctx["exc"])


@then("the resulting report removes marker tags and scrubs PII")
def then_error_sanitized(ctx: dict[str, Any]) -> None:
    report = ctx["report"]
    assert "[OK]" not in report.technical_summary
    assert "(Deferred)" not in report.technical_summary
    assert "alice@example.org" not in report.technical_summary
    assert "alice@example.org" not in report.traceback_text
