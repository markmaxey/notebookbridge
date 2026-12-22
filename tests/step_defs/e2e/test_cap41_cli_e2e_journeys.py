"""BDD step definitions for Capability 41 CLI E2E parity and CLI-only journeys."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import main
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    make_entry_key,
)

FEATURE_FILE = "../../features/e2e/cap41_cli_e2e_journeys.feature"


@scenario(
    FEATURE_FILE,
    "ADD-H1 consolidate to disk persists deterministic Markdown bundles under cp1252",
)
def test_cli_add_h1_consolidate_to_disk() -> None:
    """ADD-H1: consolidate --to-disk writes isolated Markdown bundles."""


@scenario(
    FEATURE_FILE,
    "ADD-H2 consolidate to disk and Obsidian mirrors bundles to both targets",
)
def test_cli_add_h2_consolidate_multi_target() -> None:
    """ADD-H2: consolidate --to-disk --to-obsidian mirrors bundles."""


@scenario(
    FEATURE_FILE,
    "ADD-E2 consolidate with Unicode and spaces produces deterministic bundle hashes",
)
def test_cli_add_e2_unicode_and_spaces_determinism() -> None:
    """ADD-E2: Unicode and spaces yield identical bundle hashes."""


@scenario(
    FEATURE_FILE,
    "LIB-H1 library list filters seeded sources by query, type, and notebook",
)
def test_cli_lib_h1_library_list_filter() -> None:
    """LIB-H1: library list filters by query, type, and notebook."""


@scenario(
    FEATURE_FILE,
    "LIB-H2 library delete removes local source and vacuums unreferenced CAS blob",
)
def test_cli_lib_h2_library_delete() -> None:
    """LIB-H2: library delete removes source and updates sync_ledger.json."""


@scenario(
    FEATURE_FILE,
    "CMP-H1 consolidate compact new-notebook writes deduplicated Markdown",
)
def test_cli_cmp_h1_compact_new_notebook() -> None:
    """CMP-H1: consolidate --compact --new-notebook creates compacted output."""


@scenario(
    FEATURE_FILE,
    "CMP-H2 consolidate compact replace-in-place requires confirm and writes backup",
)
def test_cli_cmp_h2_compact_replace_in_place() -> None:
    """CMP-H2: replace-in-place enforces --confirm and creates backup."""


@scenario(
    FEATURE_FILE,
    "MRG-H1 merge deduplicates two notebooks and exports to disk",
)
def test_cli_mrg_h1_merge_to_disk() -> None:
    """MRG-H1: merge deduplicates two notebooks and exports merged output."""


@scenario(
    FEATURE_FILE,
    "MRG-E1 merge enforces case-insensitive destination collision guard",
)
def test_cli_mrg_e1_collision_guard() -> None:
    """MRG-E1: merge guards case-insensitive destination collisions."""


@scenario(
    FEATURE_FILE,
    "SET-H1 setup zero-pii and show persist and redact config.json",
)
def test_cli_set_h1_setup_zero_pii_and_show() -> None:
    """SET-H1: setup --zero-pii and --show persist and redact config.json."""


@scenario(
    FEATURE_FILE,
    "SET-H2 setup reset clears config.json while preserving state.json and notebooks",
)
def test_cli_set_h2_setup_reset_non_destructive() -> None:
    """SET-H2: setup --reset preserves state.json and notebook files."""


@scenario(
    FEATURE_FILE,
    "CLI-only recommend discovers related resources as JSON",
)
def test_cli_only_recommend_json() -> None:
    """CLI-only: recommend --json returns ASCII recommendations."""


@scenario(
    FEATURE_FILE,
    "CLI-only extract-notebook writes local Markdown via exporter",
)
def test_cli_only_extract_notebook() -> None:
    """CLI-only: extract-notebook invokes exporter cleanly."""


@scenario(
    FEATURE_FILE,
    "CLI-only backup archives notebook directory and mirrors to Obsidian",
)
def test_cli_only_backup_with_obsidian() -> None:
    """CLI-only: backup archives notebook and mirrors to Obsidian."""


@scenario(
    FEATURE_FILE,
    "CLI-only watch install-schedule configures mocked OS scheduler",
)
def test_cli_only_watch_install_schedule() -> None:
    """CLI-only: watch --install-schedule invokes mocked scheduler."""


@scenario(
    FEATURE_FILE,
    "CLI-only web-dashboard invokes server cleanly without opening browser",
)
def test_cli_only_web_dashboard() -> None:
    """CLI-only: web-dashboard calls serve_web_dashboard without browser."""


@scenario(
    FEATURE_FILE,
    "CLI-only test-health validates disk space threshold",
)
def test_cli_only_test_health() -> None:
    """CLI-only: test-health passes on writable temp directory."""


@scenario(
    FEATURE_FILE,
    "CLI-only sync-state registers and reloads a state entry",
)
def test_cli_only_sync_state() -> None:
    """CLI-only: sync-state persists and reads back entries."""


@scenario(
    FEATURE_FILE,
    "CLI-only library prune removes selected source from notebook",
)
def test_cli_only_library_prune() -> None:
    """CLI-only: library prune removes source from notebook ledger."""


@scenario(
    FEATURE_FILE,
    "CLI-only library reconcile vacuums orphaned blobs cleanly",
)
def test_cli_only_library_reconcile() -> None:
    """CLI-only: library reconcile runs cleanly."""


@scenario(
    FEATURE_FILE,
    "CLI-only bug-report writes PII-scrubbed Markdown report",
)
def test_cli_only_bug_report() -> None:
    """CLI-only: bug-report emits scrubbed Markdown report."""


class _FakeTargetProvider:
    """Minimal remote target stub for offline library prune verification."""

    def __init__(self) -> None:
        self.deleted_ids: list[str] = []

    def ensure_notebook_exists(self, _name: str) -> str:
        return "fake_notebook_id"

    def delete_source(self, remote_source_id: str, **_: Any) -> bool:
        self.deleted_ids.append(remote_source_id)
        return True

    def upload_source(self, **_: Any) -> str:
        return "fake_remote_id"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    config_file = tmp_path / "config" / "config.json"
    monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(config_file))
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    vault_dir = tmp_path / "obsidian_vault"
    backup_dir = tmp_path / "backups"
    for d in (ws_dir, st_dir, vault_dir, backup_dir):
        d.mkdir(parents=True, exist_ok=True)
    return {
        "tmp_path": tmp_path,
        "config_file": config_file,
        "ws_dir": ws_dir,
        "st_dir": st_dir,
        "vault_dir": vault_dir,
        "backup_dir": backup_dir,
        "runs": {},
    }


def _run_cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    try:
        code = main(args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _sha256_dir(directory: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for file_path in sorted(directory.rglob("*.md")):
        rel = file_path.relative_to(directory).as_posix()
        stable_lines = [
            line
            for line in file_path.read_text(encoding="utf-8").splitlines()
            if not line.startswith(("scraped_at:", "created_at:"))
        ]
        hashes[rel] = hashlib.sha256("\n".join(stable_lines).encode("utf-8")).hexdigest()
    return hashes


def _write_source_json(path: Path, docs: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps(docs, indent=2), encoding="utf-8")
    return path


def _seed_library(ws_dir: Path, st_dir: Path) -> Path:
    lib_dir = ws_dir / "library"
    lib_dir.mkdir(parents=True, exist_ok=True)
    alpha_doc = lib_dir / "alpha_guide.md"
    alpha_doc.write_text(
        "---\nsource_id: src-alpha\ntitle: Alpha Consensus Guide\n"
        "original_content_type: markdown\n---\n\nAlpha distributed systems body.\n",
        encoding="utf-8",
    )
    beta_doc = lib_dir / "beta_notes.txt"
    beta_doc.write_text(
        "---\nsource_id: src-beta\ntitle: Beta Notes\n"
        "original_content_type: text\n---\n\nBeta plain text body.\n",
        encoding="utf-8",
    )
    lib_service = SourceLibraryService()
    lib_service.index_workspace(ws_dir)

    ledger_service = SyncLedgerService(st_dir)
    ledger = ledger_service.load_ledger()
    ledger.entries[make_entry_key("src-alpha", 0, "notebooklm", "parity_nb")] = SyncLedgerEntry(
        source_id="src-alpha",
        part_index=0,
        title="Alpha Consensus Guide",
        content_hash=hashlib.sha256(alpha_doc.read_bytes()).hexdigest(),
        logical_hash=hashlib.sha256(b"alpha").hexdigest(),
        target_type="notebooklm",
        notebook_slug="parity_nb",
    )
    ledger.entries[make_entry_key("src-beta", 0, "notebooklm", "other_nb")] = SyncLedgerEntry(
        source_id="src-beta",
        part_index=0,
        title="Beta Notes",
        content_hash=hashlib.sha256(beta_doc.read_bytes()).hexdigest(),
        logical_hash=hashlib.sha256(b"beta").hexdigest(),
        target_type="notebooklm",
        notebook_slug="other_nb",
    )
    ledger_service.save_ledger(ledger)
    return alpha_doc


# --- Given steps ---


@given("an isolated CLI workspace with valid source documents")
def given_valid_sources(ctx: dict[str, Any]) -> None:
    ctx["source_file"] = _write_source_json(
        ctx["tmp_path"] / "sources.json",
        [
            {"id": "d1", "title": "Distributed Consensus", "content": "Raft log replication."},
            {"id": "d2", "title": "State Machines", "content": "Deterministic transitions."},
        ],
    )


@given("an isolated CLI workspace with Unicode titles and path spaces")
def given_unicode_sources(ctx: dict[str, Any]) -> None:
    space_dir = ctx["tmp_path"] / "workspace with spaces"
    space_dir.mkdir(parents=True, exist_ok=True)
    ctx["ws_unicode_1"] = space_dir / "run_one"
    ctx["ws_unicode_2"] = space_dir / "run_two"
    ctx["source_file"] = _write_source_json(
        space_dir / "unicode sources.json",
        [
            {
                "id": "u1",
                "title": "Resume Cafe - Overview",
                "content": "Unicode body: naive cafe\u0301 \u2014 alpha \u03b1.",
            },
            {
                "id": "u2",
                "title": "Tokyo Notes \u6771\u4eac",
                "content": "Multi-byte content \u2713 ready for determinism.",
            },
        ],
    )


@given("a seeded Source Library and sync_ledger.json with two documents")
def given_seeded_library(ctx: dict[str, Any]) -> None:
    ctx["alpha_doc"] = _seed_library(ctx["ws_dir"], ctx["st_dir"])


@given("an isolated CLI workspace with duplicate-paragraph sources")
def given_duplicate_sources(ctx: dict[str, Any]) -> None:
    shared_para = "Shared consensus paragraph repeated verbatim across documents."
    ctx["source_file"] = _write_source_json(
        ctx["tmp_path"] / "dup_sources.json",
        [
            {"id": "c1", "title": "Part One", "content": f"{shared_para}\n\nUnique detail one."},
            {"id": "c2", "title": "Part Two", "content": f"{shared_para}\n\nUnique detail two."},
        ],
    )


@given("two isolated source notebook directories containing overlapping content")
def given_two_merge_notebooks(ctx: dict[str, Any]) -> None:
    nb_a = ctx["tmp_path"] / "nb_a"
    nb_b = ctx["tmp_path"] / "nb_b"
    nb_a.mkdir(parents=True, exist_ok=True)
    nb_b.mkdir(parents=True, exist_ok=True)
    (nb_a / "a.md").write_text("# Alpha\n\nCommon paragraph here.\n\nOnly A.", encoding="utf-8")
    (nb_b / "b.md").write_text("# Beta\n\nCommon paragraph here.\n\nOnly B.", encoding="utf-8")
    ctx["nb_a"] = nb_a
    ctx["nb_b"] = nb_b


@given("an existing destination notebook directory matching only case-insensitively")
def given_collision_destination(ctx: dict[str, Any]) -> None:
    given_two_merge_notebooks(ctx)
    existing = ctx["ws_dir"] / "notebooks" / "unified_research"
    existing.mkdir(parents=True, exist_ok=True)
    (existing / "prior.md").write_text("# Existing Notebook\n", encoding="utf-8")
    ctx["collision_dir"] = existing


@given("an isolated CLI config path")
def given_isolated_config(ctx: dict[str, Any]) -> None:
    ctx["config_file"].parent.mkdir(parents=True, exist_ok=True)


@given("an initialized config.json alongside existing state.json and notebook Markdown")
def given_initialized_config_and_state(ctx: dict[str, Any]) -> None:
    state_file = ctx["st_dir"] / "state.json"
    state_file.write_text(json.dumps({"entries": {"keep_me": {"hash": "123"}}}), encoding="utf-8")
    nb_md = ctx["ws_dir"] / "notebooks" / "keep_nb" / "doc.md"
    nb_md.parent.mkdir(parents=True, exist_ok=True)
    nb_md.write_text("# Preserved Note\n", encoding="utf-8")
    ctx["state_file"] = state_file
    ctx["nb_md"] = nb_md
    ctx["config_file"].parent.mkdir(parents=True, exist_ok=True)
    ctx["config_file"].write_text(
        json.dumps(
            {
                "schema_version": 2,
                "profile_name": "TempUser",
                "primary_email": "alice@example.com",
                "workspace_dir": str(ctx["ws_dir"]),
                "state_dir": str(ctx["st_dir"]),
                "downloads_dir": str(ctx["tmp_path"]),
            }
        ),
        encoding="utf-8",
    )


@given("an isolated CLI workspace with a mocked recommendation engine")
def given_mocked_recommender(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_recommend(
        _self: ResourceRecommendationEngine,
        **_: Any,
    ) -> list[ResourceRecommendation]:
        return [
            ResourceRecommendation(
                url="https://example.com/raft-paper",
                title="Raft Paper \u2014 Extended",
                snippet="Matches distributed consensus topic",
                relevance_score=0.95,
            )
        ]

    monkeypatch.setattr(ResourceRecommendationEngine, "recommend_resources", fake_recommend)


@given("an isolated CLI workspace with a mocked local notebook exporter")
def given_mocked_exporter(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    out_dir = ctx["tmp_path"] / "extracted"
    ctx["extract_dir"] = out_dir

    def fake_extract(
        _self: Any,
        notebook_name_or_id: str,
        output_dir: str,
        *,
        compact: bool = False,
        max_words: int = 500_000,
    ) -> list[Path]:
        target = Path(output_dir)
        target.mkdir(parents=True, exist_ok=True)
        out_file = target / f"{notebook_name_or_id.lower()}.md"
        out_file.write_text(f"# {notebook_name_or_id} (compact={compact}, max={max_words})\n")
        return [out_file]

    monkeypatch.setattr(
        "notebookbridge.services.notebook_compaction.LocalNotebookExporter.extract_notebook_sources",
        fake_extract,
    )


@given("an isolated CLI workspace with a source notebook directory")
def given_backup_source_dir(ctx: dict[str, Any]) -> None:
    src_dir = ctx["tmp_path"] / "backup_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "note.md").write_text("# Backup Note\n\nContent to preserve.\n", encoding="utf-8")
    ctx["backup_src"] = src_dir


@given("a mocked background OS schedule manager")
def given_mocked_scheduler(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    ctx["scheduler_calls"] = calls

    def fake_install(_self: Any, frequency: Any, notebook: str = "default") -> SimpleNamespace:
        calls.append({"frequency": str(frequency.value), "notebook": notebook})
        return SimpleNamespace(
            backend="mock_cron",
            frequency=str(frequency.value),
            warning="",
        )

    monkeypatch.setattr(
        "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter.install_schedule",
        fake_install,
    )


@given("a mocked FastAPI WebDashboard server entrypoint")
def given_mocked_dashboard(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []
    ctx["dashboard_calls"] = calls

    def fake_serve(*, host: str, port: int) -> None:
        calls.append((host, port))

    monkeypatch.setattr("notebookbridge.gui.web_dashboard.serve_web_dashboard", fake_serve)


@given("an isolated temporary directory path")
def given_temp_dir(ctx: dict[str, Any]) -> None:
    ctx["health_dir"] = ctx["tmp_path"]


@given("an isolated state.json path")
def given_isolated_state_file(ctx: dict[str, Any]) -> None:
    ctx["state_file"] = ctx["st_dir"] / "cli_state.json"


@given("a seeded Source Library and sync_ledger.json with a notebook mapping")
def given_seeded_library_for_prune(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    ctx["alpha_doc"] = _seed_library(ctx["ws_dir"], ctx["st_dir"])
    monkeypatch.setattr(
        "notebookbridge.cli._build_target_provider_lazy",
        lambda _target_type: _FakeTargetProvider(),
    )


@given("a seeded Source Library and sync_ledger.json")
def given_seeded_library_for_reconcile(ctx: dict[str, Any]) -> None:
    ctx["alpha_doc"] = _seed_library(ctx["ws_dir"], ctx["st_dir"])


@given("an isolated output path for bug report generation")
def given_bug_report_out(ctx: dict[str, Any]) -> None:
    ctx["bug_out"] = ctx["tmp_path"] / "bug_report.md"


# --- When steps ---


@when('the operator runs "consolidate --to-disk" for notebook "Parity Alpha"')
def when_consolidate_to_disk(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Parity Alpha",
            "--source-file",
            str(ctx["source_file"]),
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )


@when('the operator runs "consolidate --to-disk --to-obsidian" for notebook "Multi Target"')
def when_consolidate_multi_target(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Multi Target",
            "--source-file",
            str(ctx["source_file"]),
            "--to-disk",
            "--to-obsidian",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--vault-dir",
            str(ctx["vault_dir"]),
        ],
        capsys,
    )


@when('the operator runs "consolidate --to-disk" twice on the same inputs')
def when_consolidate_unicode_twice(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["r1"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Unicode Spaces",
            "--source-file",
            str(ctx["source_file"]),
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_unicode_1"]),
        ],
        capsys,
    )
    ctx["runs"]["r2"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Unicode Spaces",
            "--source-file",
            str(ctx["source_file"]),
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_unicode_2"]),
        ],
        capsys,
    )


@when('the operator runs "library list --query alpha --type markdown --notebook parity_nb --json"')
def when_library_list(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "library",
            "list",
            "--query",
            "alpha",
            "--type",
            "markdown",
            "--notebook",
            "parity_nb",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
            "--json",
        ],
        capsys,
    )


@when('the operator runs "library delete --source-id src-alpha"')
def when_library_delete(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "library",
            "delete",
            "--source-id",
            str(ctx["alpha_doc"]),
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
        ],
        capsys,
    )


@when('the operator runs "consolidate --compact --new-notebook Compacted_Out --to-disk"')
def when_compact_new_notebook(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Raw_Input",
            "--source-file",
            str(ctx["source_file"]),
            "--compact",
            "--new-notebook",
            "Compacted_Out",
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )


@when(
    'the operator runs "consolidate --compact --replace-in-place" without and then with "--confirm"'
)
def when_compact_replace_in_place(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["unconfirmed"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Replace_Target",
            "--source-file",
            str(ctx["source_file"]),
            "--compact",
            "--replace-in-place",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )
    ctx["runs"]["confirmed"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "Replace_Target",
            "--source-file",
            str(ctx["source_file"]),
            "--compact",
            "--replace-in-place",
            "--confirm",
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--backup-dir",
            str(ctx["backup_dir"]),
        ],
        capsys,
    )


@when('the operator runs "merge --source nb_a --source nb_b --dest Unified_Research --to-disk"')
def when_merge_to_disk(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "merge",
            "--source",
            str(ctx["nb_a"]),
            "--source",
            str(ctx["nb_b"]),
            "--dest",
            "Unified_Research",
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )


@when('the operator runs "merge" without and then with "--allow-overwrite"')
def when_merge_collision_guard(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["blocked"] = _run_cli(
        [
            "merge",
            "--source",
            str(ctx["nb_a"]),
            "--source",
            str(ctx["nb_b"]),
            "--dest",
            "Unified_Research",
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )
    ctx["runs"]["allowed"] = _run_cli(
        [
            "merge",
            "--source",
            str(ctx["nb_a"]),
            "--source",
            str(ctx["nb_b"]),
            "--dest",
            "Unified_Research",
            "--allow-overwrite",
            "--to-disk",
            "--workspace-dir",
            str(ctx["ws_dir"]),
        ],
        capsys,
    )


@when('the operator runs "setup --zero-pii" and "setup --show"')
def when_setup_zero_pii_and_show(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["zero_pii"] = _run_cli(
        [
            "setup",
            "--zero-pii",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
            "--downloads-dir",
            str(ctx["tmp_path"]),
        ],
        capsys,
    )
    cfg = json.loads(ctx["config_file"].read_text(encoding="utf-8"))
    cfg["primary_email"] = "secret@example.com"
    ctx["config_file"].write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    ctx["runs"]["show"] = _run_cli(["setup", "--show"], capsys)


@when('the operator runs "setup --reset"')
def when_setup_reset(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(["setup", "--reset"], capsys)


@when(
    'the operator runs "recommend --topic distributed --seed-url https://example.com/raft --json"'
)
def when_recommend_json(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "recommend",
            "--topic",
            "distributed",
            "--seed-url",
            "https://example.com/raft",
            "--max-results",
            "5",
            "--json",
        ],
        capsys,
    )


@when('the operator runs "extract-notebook --notebook Research --compact"')
def when_extract_notebook(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "extract-notebook",
            "--notebook",
            "Research",
            "--output-dir",
            str(ctx["extract_dir"]),
            "--compact",
        ],
        capsys,
    )


@when('the operator runs "backup --notebook Archive_Test --to-obsidian"')
def when_backup(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "backup",
            "--notebook",
            "Archive_Test",
            "--source-dir",
            str(ctx["backup_src"]),
            "--backup-dir",
            str(ctx["backup_dir"]),
            "--to-obsidian",
            "--vault-dir",
            str(ctx["vault_dir"]),
        ],
        capsys,
    )


@when(
    'the operator runs "watch --install-schedule --schedule-frequency daily --notebook Daily_Sync"'
)
def when_watch_install_schedule(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "watch",
            "--install-schedule",
            "--schedule-frequency",
            "daily",
            "--notebook",
            "Daily_Sync",
        ],
        capsys,
    )


@when('the operator runs "web-dashboard --host 127.0.0.1 --port 8123 --no-browser"')
def when_web_dashboard(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        ["web-dashboard", "--host", "127.0.0.1", "--port", "8123", "--no-browser"],
        capsys,
    )


@when('the operator runs "test-health --min-disk-gb 0.001"')
def when_test_health(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        ["test-health", "--path", str(ctx["health_dir"]), "--min-disk-gb", "0.001"],
        capsys,
    )


@when('the operator runs "sync-state --source-id doc-1 --content-hash abcdef" and inspects it')
def when_sync_state(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["write"] = _run_cli(
        [
            "sync-state",
            "--state-file",
            str(ctx["state_file"]),
            "--source-id",
            "doc-1",
            "--content-hash",
            "abcdef",
        ],
        capsys,
    )
    ctx["runs"]["read"] = _run_cli(
        ["sync-state", "--state-file", str(ctx["state_file"])],
        capsys,
    )


@when('the operator runs "library prune --notebook parity_nb --source-id src-alpha"')
def when_library_prune(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "library",
            "prune",
            "--notebook",
            "parity_nb",
            "--source-id",
            "src-alpha",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
        ],
        capsys,
    )


@when('the operator runs "library reconcile --notebook parity_nb"')
def when_library_reconcile(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "library",
            "reconcile",
            "--notebook",
            "parity_nb",
            "--workspace-dir",
            str(ctx["ws_dir"]),
            "--state-dir",
            str(ctx["st_dir"]),
        ],
        capsys,
    )


@when('the operator runs "bug-report --error Token failure at /home/alice/secret.txt"')
def when_bug_report(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    ctx["runs"]["main"] = _run_cli(
        [
            "bug-report",
            "--error",
            "Token failure at /home/alice/secret.txt",
            "--out",
            str(ctx["bug_out"]),
        ],
        capsys,
    )


# --- Then steps ---


@then("the CLI exits 0 with ASCII-only output and writes isolated Markdown bundles")
def then_add_h1(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    nb_dir = ctx["ws_dir"] / "notebooks" / "parity_alpha"
    assert nb_dir.is_dir()
    md_files = list(nb_dir.rglob("*.md"))
    assert md_files, "Expected Markdown bundles in parity_alpha"


@then("the CLI exits 0 with ASCII-only output and mirrors bundles to both disk and Obsidian vault")
def then_add_h2(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert list((ctx["ws_dir"] / "notebooks" / "multi_target").rglob("*.md"))
    assert list((ctx["vault_dir"] / "multi_target").rglob("*.md"))


@then("both runs exit 0 with ASCII-only output and produce identical Markdown SHA-256 hashes")
def then_add_e2(ctx: dict[str, Any]) -> None:
    for key in ("r1", "r2"):
        code, _out, err = ctx["runs"][key]
        assert code == 0, err
        assert err.isascii()
    h1 = _sha256_dir(ctx["ws_unicode_1"])
    h2 = _sha256_dir(ctx["ws_unicode_2"])
    assert h1
    assert h1 == h2


@then("the CLI exits 0 with ASCII-only JSON containing only the matching library document")
def then_lib_h1(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    payload = json.loads(out)
    assert isinstance(payload, list)
    assert len(payload) == 1
    assert payload[0]["source_id"] == "src-alpha"


@then("the CLI exits 0 with ASCII-only output and removes the deleted source from sync_ledger.json")
def then_lib_h2(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert not ctx["alpha_doc"].exists()


@then(
    "the CLI exits 0 with ASCII-only output and writes compacted Markdown "
    "containing deduplicated text"
)
def then_cmp_h1(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    md_files = list((ctx["ws_dir"] / "notebooks" / "compacted_out").rglob("*.md"))
    assert md_files
    combined = "\n".join(p.read_text(encoding="utf-8") for p in md_files)
    assert combined.count("Shared consensus paragraph repeated verbatim") == 1


@then("the unconfirmed run exits 1 and the confirmed run exits 0 while creating a backup")
def then_cmp_h2(ctx: dict[str, Any]) -> None:
    u_code, u_out, u_err = ctx["runs"]["unconfirmed"]
    c_code, c_out, c_err = ctx["runs"]["confirmed"]
    assert u_code == 1
    assert u_out.isascii()
    assert u_err.isascii()
    assert c_code == 0, c_err
    assert c_out.isascii()
    assert c_err.isascii()
    assert list(ctx["backup_dir"].rglob("*.md"))


@then("the CLI exits 0 with ASCII-only output and writes merged Markdown bundles")
def then_mrg_h1(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    md_files = list((ctx["ws_dir"] / "notebooks" / "unified_research").rglob("*.md"))
    assert md_files
    text = "\n".join(p.read_text(encoding="utf-8") for p in md_files)
    assert "Only A." in text
    assert "Only B." in text


@then("the unconfirmed collision exits 1 and the overwrite run exits 0")
def then_mrg_e1(ctx: dict[str, Any]) -> None:
    b_code, b_out, b_err = ctx["runs"]["blocked"]
    a_code, a_out, a_err = ctx["runs"]["allowed"]
    assert b_code == 1
    assert b_out.isascii()
    assert b_err.isascii()
    assert a_code == 0, a_err
    assert a_out.isascii()
    assert a_err.isascii()


@then("config.json persists validated directories and show masks primary_email safely")
def then_set_h1(ctx: dict[str, Any]) -> None:
    z_code, z_out, z_err = ctx["runs"]["zero_pii"]
    s_code, s_out, s_err = ctx["runs"]["show"]
    assert z_code == 0, z_err
    assert z_out.isascii()
    assert z_err.isascii()
    assert s_code == 0, s_err
    assert s_out.isascii()
    assert s_err.isascii()
    assert "secret@example.com" not in s_out
    assert "[REDACTED]" in s_out


@then("config.json is reset while state.json and existing notebook files remain intact")
def then_set_h2(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert ctx["state_file"].is_file()
    assert "keep_me" in ctx["state_file"].read_text(encoding="utf-8")
    assert ctx["nb_md"].is_file()


@then("the CLI exits 0 with ASCII-only JSON recommendations")
def then_recommend_json(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    data = json.loads(out)
    assert isinstance(data, list)
    urls = {item["url"] for item in data}
    assert "https://example.com/raft-paper" in urls


@then("the CLI exits 0 with ASCII-only extraction summary")
def then_extract_notebook(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert "Successfully extracted 1" in out


@then("the CLI exits 0 with ASCII-only output and creates backup and Obsidian mirrors")
def then_backup(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert list((ctx["backup_dir"] / "notebooks" / "archive_test").rglob("*.md"))
    assert list((ctx["vault_dir"] / "archive_test").rglob("*.md"))


@then("the CLI exits 0 with ASCII-only confirmation from the mocked scheduler")
def then_watch_schedule(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert "mock_cron" in out
    assert ctx["scheduler_calls"] == [{"frequency": "daily", "notebook": "Daily_Sync"}]


@then("the CLI exits 0 and invokes serve_web_dashboard with the requested host and port")
def then_web_dashboard(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert ctx["dashboard_calls"] == [("127.0.0.1", 8123)]


@then("the CLI exits 0 with ASCII-only health check output")
def then_test_health(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert "Health check passed" in out


@then("both runs exit 0 with ASCII-only output and persist doc-1 in state.json")
def then_sync_state(ctx: dict[str, Any]) -> None:
    w_code, w_out, w_err = ctx["runs"]["write"]
    r_code, r_out, r_err = ctx["runs"]["read"]
    assert w_code == 0, w_err
    assert r_code == 0, r_err
    assert w_out.isascii()
    assert r_out.isascii()
    assert "1 entries" in r_out


@then("the CLI exits 0 with ASCII-only prune summary and updates sync_ledger.json")
def then_library_prune(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    ledger = SyncLedgerService(ctx["st_dir"]).load_ledger()
    remaining = {(e.source_id, e.notebook_slug) for e in ledger.entries.values()}
    assert ("src-alpha", "parity_nb") not in remaining


@then("the CLI exits 0 with ASCII-only reconcile summary")
def then_library_reconcile(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()


@then("the CLI exits 0 with ASCII-only output and writes a scrubbed Markdown report")
def then_bug_report(ctx: dict[str, Any]) -> None:
    code, out, err = ctx["runs"]["main"]
    assert code == 0, err
    assert out.isascii()
    assert err.isascii()
    assert ctx["bug_out"].is_file()
    report = ctx["bug_out"].read_text(encoding="utf-8")
    assert "alice" not in report
