"""BDD step definitions for 32.4 CLI Use-Case Parity."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import COMMAND_HANDLERS, main
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)

FEATURE_FILE = "../../features/core_domain/cli_use_case_parity.feature"


@scenario(
    FEATURE_FILE,
    "Initialize, inspect, reset, and configure zero-PII setup via notebookbridge setup",
)
def test_setup_cli_zero_pii_inspect_configure_and_reset() -> None:
    """Verify notebookbridge setup zero-PII initialization, inspection, update, and reset."""


@scenario(
    FEATURE_FILE,
    "Chain consolidate destination flags and run recommend, merge, and backup CLI commands",
)
def test_chained_consolidate_and_recommend_merge_backup_cli() -> None:
    """Verify chained consolidate and standalone recommend, merge, and backup CLI commands."""


@scenario(
    FEATURE_FILE,
    "Safely handle malformed config, traversal payloads, and non-ASCII inputs",
)
def test_safely_handle_malformed_config_traversal_payloads() -> None:
    """Verify safe handling of malformed config, traversal inputs, and non-ASCII titles."""


@pytest.fixture
def cli_ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Provide isolated config and filesystem context for CLI parity scenarios."""
    config_file = tmp_path / "config" / "config.json"
    monkeypatch.setenv("NOTEBOOKBRIDGE_CONFIG_PATH", str(config_file))
    return {
        "tmp_path": tmp_path,
        "config_file": config_file,
        "runs": {},
    }


def _run_cli(
    args: list[str],
    capsys: pytest.CaptureFixture[str],
) -> tuple[int, str, str]:
    """Invoke CLI main() and capture exit code, stdout, and stderr."""
    try:
        code = main(args)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@given("the notebookbridge CLI entrypoint")
def given_cli_entrypoint(cli_ctx: dict[str, Any]) -> None:
    tmp_path: Path = cli_ctx["tmp_path"]
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    state_file = st_dir / "state.json"
    state_file.write_text(json.dumps({"entries": {"src1": {"hash": "abc"}}}), encoding="utf-8")

    nb_doc = ws_dir / "notebooks" / "alpha" / "existing.md"
    nb_doc.parent.mkdir(parents=True, exist_ok=True)
    nb_doc.write_text("# Existing Alpha Note\n", encoding="utf-8")

    blocking_file = tmp_path / "not_a_directory.txt"
    blocking_file.write_text("file blocking dir creation", encoding="utf-8")

    cli_ctx.update(
        {
            "ws_dir": ws_dir,
            "ws_dir_2": tmp_path / "workspace_updated",
            "st_dir": st_dir,
            "dl_dir": dl_dir,
            "state_file": state_file,
            "nb_doc": nb_doc,
            "blocking_file": blocking_file,
        }
    )


@when(
    'the user runs "notebookbridge setup" with "--zero-pii", "--show", '
    '"--workspace-dir", or "--reset"'
)
def when_running_setup_variants(
    cli_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]

    runs["zero_pii"] = _run_cli(
        [
            "setup",
            "--zero-pii",
            "--workspace-dir",
            str(cli_ctx["ws_dir"]),
            "--state-dir",
            str(cli_ctx["st_dir"]),
            "--downloads-dir",
            str(cli_ctx["dl_dir"]),
        ],
        capsys,
    )
    cli_ctx["after_zero_pii"] = (
        json.loads(cli_ctx["config_file"].read_text(encoding="utf-8"))
        if cli_ctx["config_file"].exists()
        else None
    )

    # Inject a primary_email to verify --show masks PII safely
    if cli_ctx["after_zero_pii"] is not None:
        injected = dict(cli_ctx["after_zero_pii"])
        injected["primary_email"] = "sensitive@example.com"
        cli_ctx["config_file"].write_text(json.dumps(injected, indent=2), encoding="utf-8")

    runs["show"] = _run_cli(["setup", "--show"], capsys)

    runs["update"] = _run_cli(
        [
            "setup",
            "--profile-name",
            "Researcher",
            "--workspace-dir",
            str(cli_ctx["ws_dir_2"]),
        ],
        capsys,
    )
    cli_ctx["after_update"] = (
        json.loads(cli_ctx["config_file"].read_text(encoding="utf-8"))
        if cli_ctx["config_file"].exists()
        else None
    )

    runs["bad_dir"] = _run_cli(
        ["setup", "--workspace-dir", str(cli_ctx["blocking_file"])],
        capsys,
    )

    runs["reset"] = _run_cli(["setup", "--reset"], capsys)
    cli_ctx["after_reset"] = (
        json.loads(cli_ctx["config_file"].read_text(encoding="utf-8"))
        if cli_ctx["config_file"].exists()
        else None
    )


@then(
    "config.json is initialized, displayed safely, updated with validated writable directories, "
    "or non-destructively reset while preserving state.json"
)
def then_verify_setup_variants(cli_ctx: dict[str, Any]) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]

    # Zero-PII initialization
    code, out, err = runs["zero_pii"]
    assert code == 0, f"setup --zero-pii failed: {err}"
    assert out.isascii()
    assert err.isascii()
    cfg_zero = cli_ctx["after_zero_pii"]
    assert cfg_zero["schema_version"] == 2
    assert "setup_completed" not in cfg_zero
    assert "default_export_target" not in cfg_zero
    assert cfg_zero["profile_name"] == ""
    assert cfg_zero["primary_email"] == ""
    assert Path(cfg_zero["workspace_dir"]) == cli_ctx["ws_dir"].resolve()

    # Safe display masks PII
    code, out, err = runs["show"]
    assert code == 0
    assert out.isascii()
    assert "sensitive@example.com" not in out
    assert "[REDACTED]" in out

    # Validated directory update
    code, out, err = runs["update"]
    assert code == 0, f"setup update failed: {err}"
    cfg_upd = cli_ctx["after_update"]
    assert cfg_upd["profile_name"] == "Researcher"
    assert Path(cfg_upd["workspace_dir"]) == cli_ctx["ws_dir_2"].resolve()
    assert cli_ctx["ws_dir_2"].is_dir()

    # Invalid directory rejected non-zero
    code, out, err = runs["bad_dir"]
    assert code == 1
    assert "[ERROR]" in err
    assert err.isascii()

    # Non-destructive reset preserves state.json and notebooks/
    code, out, err = runs["reset"]
    assert code == 0
    assert out.isascii()
    cfg_reset = cli_ctx["after_reset"]
    assert cfg_reset["schema_version"] == 2
    assert "setup_completed" not in cfg_reset
    assert "default_export_target" not in cfg_reset
    assert cfg_reset["profile_name"] == ""
    assert cfg_reset["primary_email"] == ""
    assert cli_ctx["state_file"].exists()
    assert "src1" in cli_ctx["state_file"].read_text(encoding="utf-8")
    assert cli_ctx["nb_doc"].exists()


@given("local source documents, browser bookmarks, and existing notebook directories")
def given_local_sources_bookmarks_and_notebooks(cli_ctx: dict[str, Any]) -> None:
    tmp_path: Path = cli_ctx["tmp_path"]
    ws_dir = tmp_path / "workspace"
    vault_dir = tmp_path / "obsidian_vault"
    backup_dir = tmp_path / "backups"
    ws_dir.mkdir(parents=True, exist_ok=True)
    vault_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    source_file = tmp_path / "sources.json"
    source_file.write_text(
        json.dumps(
            [
                {
                    "id": "doc_bias_1",
                    "title": "Algorithmic Bias Notes",
                    "content": (
                        "Algorithmic bias and fairness metrics in machine learning models.\n\n"
                        "Shared paragraph about fairness auditing across training datasets."
                    ),
                },
                {
                    "id": "doc_bias_2",
                    "title": "Fairness Evaluation",
                    "content": (
                        "Shared paragraph about fairness auditing across training datasets.\n\n"
                        "Unique paragraph covering mitigation strategies for ethical AI."
                    ),
                },
            ]
        ),
        encoding="utf-8",
    )

    bookmarks_file = tmp_path / "bookmarks.html"
    bookmarks_file.write_text(
        """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
  <DT><H3>AI Ethics</H3>
  <DL><p>
    <DT><A HREF="https://ai-ethics-lab.org/guide">AI Ethics Guide</A>
    <DT><A HREF="https://fairness-ml-hub.org/checklist">Fairness Checklist</A>
  </DL><p>
</DL><p>
""",
        encoding="utf-8",
    )

    nb_alpha = tmp_path / "nb_alpha"
    nb_alpha.mkdir()
    (nb_alpha / "note_a.md").write_text(
        "# Alpha Note\n\nAlpha unique research insights on distributed systems.\n",
        encoding="utf-8",
    )
    (nb_alpha / "extra.json").write_text(
        json.dumps(
            [
                {
                    "id": "scanned_pdf",
                    "title": "Scanned Diagram PDF",
                    "content": "",
                    "extractable": False,
                }
            ]
        ),
        encoding="utf-8",
    )

    nb_beta = tmp_path / "nb_beta"
    nb_beta.mkdir()
    (nb_beta / "note_b.md").write_text(
        "# Beta Note\n\nBeta unique architecture notes on consensus algorithms.\n",
        encoding="utf-8",
    )

    cli_ctx.update(
        {
            "ws_dir": ws_dir,
            "vault_dir": vault_dir,
            "backup_dir": backup_dir,
            "source_file": source_file,
            "bookmarks_file": bookmarks_file,
            "nb_alpha": nb_alpha,
            "nb_beta": nb_beta,
            "missing_file": tmp_path / "does_not_exist.json",
            "missing_bookmarks": tmp_path / "missing_bookmarks.html",
        }
    )


@when(
    'the user runs "notebookbridge consolidate" with "--bookmarks", "--to-disk", '
    '"--to-obsidian", and "--backup-dir", or runs "recommend", "merge", and "backup"'
)
def when_running_consolidate_recommend_merge_backup(
    cli_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]
    ws_dir = str(cli_ctx["ws_dir"])
    vault_dir = str(cli_ctx["vault_dir"])
    backup_dir = str(cli_ctx["backup_dir"])

    # 1. Chained consolidate with bookmarks + disk + obsidian + backup
    runs["consolidate_chained"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "AI Research: 2026",
            "--source-file",
            str(cli_ctx["source_file"]),
            "--bookmarks",
            str(cli_ctx["bookmarks_file"]),
            "--to-disk",
            "--to-obsidian",
            "--backup-dir",
            backup_dir,
            "--workspace-dir",
            ws_dir,
            "--vault-dir",
            vault_dir,
        ],
        capsys,
    )

    # 2. Compact with replace-in-place guard (without --confirm fails, with --confirm succeeds)
    runs["consolidate_replace_no_confirm"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "AI Research: 2026",
            "--source-file",
            str(cli_ctx["source_file"]),
            "--compact",
            "--replace-in-place",
        ],
        capsys,
    )
    runs["consolidate_replace_confirmed"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "AI Research: 2026",
            "--source-file",
            str(cli_ctx["source_file"]),
            "--compact",
            "--replace-in-place",
            "--confirm",
            "--backup-dir",
            backup_dir,
        ],
        capsys,
    )
    runs["consolidate_new_notebook"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "AI Research: 2026",
            "--source-file",
            str(cli_ctx["source_file"]),
            "--compact",
            "--new-notebook",
            "AI Compacted",
            "--to-disk",
            "--workspace-dir",
            ws_dir,
        ],
        capsys,
    )

    # 3. TD-005 missing input guards on consolidate
    runs["consolidate_missing_source"] = _run_cli(
        ["consolidate", "--source-file", str(cli_ctx["missing_file"])],
        capsys,
    )
    runs["consolidate_missing_bookmarks"] = _run_cli(
        ["consolidate", "--bookmarks", str(cli_ctx["missing_bookmarks"])],
        capsys,
    )

    # 4. Recommend command (JSON + missing file guard)
    runs["recommend_json"] = _run_cli(
        [
            "recommend",
            "--topic",
            "algorithmic bias",
            "--source-file",
            str(cli_ctx["source_file"]),
            "--seed-url",
            "https://example.org/bias-primer",
            "--max-results",
            "5",
            "--json",
        ],
        capsys,
    )
    runs["recommend_missing"] = _run_cli(
        ["recommend", "--source-file", str(cli_ctx["missing_file"])],
        capsys,
    )

    # 5. Merge command (normal + unextractable warning + collision guard + overwrite + dry-run + <2)
    runs["merge_dry_run"] = _run_cli(
        [
            "merge",
            "--source",
            str(cli_ctx["nb_alpha"]),
            "--source",
            str(cli_ctx["nb_beta"]),
            "--dest",
            "DryRun Preview",
            "--dry-run",
            "--to-disk",
            "--workspace-dir",
            ws_dir,
        ],
        capsys,
    )
    runs["merge_exec"] = _run_cli(
        [
            "merge",
            "--source",
            str(cli_ctx["nb_alpha"]),
            "--source",
            str(cli_ctx["nb_beta"]),
            "--dest",
            "Merged Study",
            "--to-disk",
            "--to-obsidian",
            "--workspace-dir",
            ws_dir,
            "--vault-dir",
            vault_dir,
        ],
        capsys,
    )
    runs["merge_collision"] = _run_cli(
        [
            "merge",
            "--source",
            str(cli_ctx["nb_alpha"]),
            "--source",
            str(cli_ctx["nb_beta"]),
            "--dest",
            "Merged Study",
            "--to-disk",
            "--workspace-dir",
            ws_dir,
        ],
        capsys,
    )
    runs["merge_overwrite"] = _run_cli(
        [
            "merge",
            "--source",
            str(cli_ctx["nb_alpha"]),
            "--source",
            str(cli_ctx["nb_beta"]),
            "--dest",
            "Merged Study",
            "--allow-overwrite",
            "--to-disk",
            "--workspace-dir",
            ws_dir,
        ],
        capsys,
    )
    runs["merge_too_few"] = _run_cli(
        ["merge", "--source", str(cli_ctx["nb_alpha"]), "--dest", "Single Fail"],
        capsys,
    )
    runs["merge_missing"] = _run_cli(
        [
            "merge",
            "--source",
            str(cli_ctx["nb_alpha"]),
            "--source",
            str(cli_ctx["missing_file"]),
            "--dest",
            "Missing Fail",
        ],
        capsys,
    )

    # 6. Backup command (isolated disk + obsidian + missing input + path traversal guard)
    runs["backup_exec"] = _run_cli(
        [
            "backup",
            "--notebook",
            "Backup Target/01",
            "--source-dir",
            str(cli_ctx["nb_alpha"]),
            "--backup-dir",
            backup_dir,
            "--to-obsidian",
            "--vault-dir",
            vault_dir,
        ],
        capsys,
    )
    runs["backup_missing"] = _run_cli(
        [
            "backup",
            "--notebook",
            "Backup Target/01",
            "--source-file",
            str(cli_ctx["missing_file"]),
            "--backup-dir",
            backup_dir,
        ],
        capsys,
    )
    runs["backup_traversal"] = _run_cli(
        [
            "backup",
            "--notebook",
            "../escape",
            "--source-dir",
            str(cli_ctx["nb_alpha"]),
            "--backup-dir",
            backup_dir,
        ],
        capsys,
    )

    # 7. Bug report subcommand
    runs["bug_report"] = _run_cli(
        [
            "bug-report",
            "--message",
            "Test CLI error",
            "--out",
            str(cli_ctx["tmp_path"] / "bug.md"),
        ],
        capsys,
    )
    runs["bug_report_error"] = _run_cli(
        [
            "bug-report",
            "--error",
            "Test CLI error",
            "--output-zip",
            str(cli_ctx["tmp_path"] / "bug.zip"),
        ],
        capsys,
    )

    # 8. Health subcommand
    runs["health"] = _run_cli(["health"], capsys)
    runs["health_json"] = _run_cli(["health", "--json"], capsys)

    # 9. Library subcommands
    runs["library_list"] = _run_cli(
        ["library", "list", "--workspace-dir", ws_dir],
        capsys,
    )
    runs["library_list_json"] = _run_cli(
        ["library", "list", "--workspace-dir", ws_dir, "--json"],
        capsys,
    )
    runs["library_reconcile"] = _run_cli(
        ["library", "reconcile", "--workspace-dir", ws_dir],
        capsys,
    )
    runs["library_delete"] = _run_cli(
        ["library", "delete", "--source-id", "doc_bias_1", "--workspace-dir", ws_dir],
        capsys,
    )


@then(
    "every command enforces per-notebook isolation under notebooks/<notebook_slug>/, "
    "executes the requested pipeline targets, and exits non-zero on missing inputs"
)
def then_verify_consolidate_recommend_merge_backup(cli_ctx: dict[str, Any]) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]
    ws_dir: Path = cli_ctx["ws_dir"]
    vault_dir: Path = cli_ctx["vault_dir"]
    backup_dir: Path = cli_ctx["backup_dir"]

    # Verify all 16 subcommands registered
    assert len(COMMAND_HANDLERS) == 16
    for cmd in (
        "setup",
        "recommend",
        "merge",
        "backup",
        "consolidate",
        "health",
        "library",
        "pull",
    ):
        assert cmd in COMMAND_HANDLERS

    # Every run produces ASCII-only stdout/stderr
    for name, (_, out, err) in runs.items():
        assert out.isascii(), f"Non-ASCII stdout in {name}: {out!r}"
        assert err.isascii(), f"Non-ASCII stderr in {name}: {err!r}"

    assert runs["bug_report"][0] == 0
    assert runs["bug_report_error"][0] == 0
    assert (cli_ctx["tmp_path"] / "bug.zip").exists()

    assert runs["health"][0] in (0, 1)
    assert runs["health_json"][0] in (0, 1)

    assert runs["library_list"][0] == 0
    assert runs["library_list_json"][0] == 0
    assert runs["library_reconcile"][0] == 0
    assert runs["library_delete"][0] == 0

    # 1. Chained consolidate outputs under notebooks/ai_research_2026/ and obsidian vault
    code, out, err = runs["consolidate_chained"]
    assert code == 0, f"consolidate_chained failed: {err}"
    assert list((ws_dir / "notebooks" / "ai_research_2026").glob("*.md"))
    assert list((vault_dir / "ai_research_2026").glob("*.md"))
    assert list((backup_dir / "notebooks" / "ai_research_2026").glob("*.md"))

    # 2. Compact replace-in-place & new-notebook
    assert runs["consolidate_replace_no_confirm"][0] == 1
    assert "[ERROR]" in runs["consolidate_replace_no_confirm"][2]
    assert runs["consolidate_replace_confirmed"][0] == 0
    assert runs["consolidate_new_notebook"][0] == 0
    assert list((ws_dir / "notebooks" / "ai_compacted").glob("*.md"))

    # 3. TD-005 missing input guards
    assert runs["consolidate_missing_source"][0] == 1
    assert "[ERROR]" in runs["consolidate_missing_source"][2]
    assert runs["consolidate_missing_bookmarks"][0] == 1
    assert "[ERROR]" in runs["consolidate_missing_bookmarks"][2]

    # 4. Recommend JSON output and missing source guard
    code, out, err = runs["recommend_json"]
    assert code == 0, f"recommend_json failed: {err}"
    recs = json.loads(out)
    assert isinstance(recs, list)
    assert len(recs) >= 1
    rec_urls = {r["url"] for r in recs}
    assert "https://example.org/bias-primer" in rec_urls
    assert runs["recommend_missing"][0] == 1
    assert "[ERROR]" in runs["recommend_missing"][2]

    # 5. Merge dry-run, execution, unextractable warning, collision guard, overwrite, error paths
    assert runs["merge_dry_run"][0] == 0
    assert not (ws_dir / "notebooks" / "dryrun_preview").exists()

    code, out, err = runs["merge_exec"]
    assert code == 0, f"merge_exec failed: {err}"
    assert "[WARN]" in out
    assert "Scanned Diagram PDF" in out
    assert list((ws_dir / "notebooks" / "merged_study").glob("*.md"))
    assert list((vault_dir / "merged_study").glob("*.md"))

    assert runs["merge_collision"][0] == 1
    assert "[ERROR]" in runs["merge_collision"][2]
    assert runs["merge_overwrite"][0] == 0
    assert runs["merge_too_few"][0] == 1
    assert "[ERROR]" in runs["merge_too_few"][2]
    assert runs["merge_missing"][0] == 1
    assert "[ERROR]" in runs["merge_missing"][2]

    # 6. Backup isolation + error guards
    code, out, err = runs["backup_exec"]
    assert code == 0, f"backup_exec failed: {err}"
    assert list((backup_dir / "notebooks" / "backup_target_01").glob("*.md"))
    assert list((vault_dir / "backup_target_01").glob("*.md"))
    assert runs["backup_missing"][0] == 1
    assert "[ERROR]" in runs["backup_missing"][2]
    assert runs["backup_traversal"][0] == 1
    assert "[ERROR]" in runs["backup_traversal"][2]


@given(
    "malformed config.json, non-UTF-8 --source-file, traversal notebook name, "
    "or non-ASCII recommend titles"
)
def given_malformed_inputs(cli_ctx: dict[str, Any]) -> None:
    tmp_path: Path = cli_ctx["tmp_path"]

    config_file: Path = cli_ctx["config_file"]
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text("{bad json", encoding="utf-8")

    bad_utf8 = tmp_path / "bad.txt"
    bad_utf8.write_bytes(b"\xff\xfe\xff")

    non_ascii_src = tmp_path / "non_ascii.json"
    non_ascii_src.write_text(
        json.dumps([{"title": "Caff\u00e9", "url": "http://caffe", "content": "Content"}]),
        encoding="utf-8",
    )

    cli_ctx.update(
        {
            "bad_utf8_file": bad_utf8,
            "non_ascii_file": non_ascii_src,
        }
    )


@when("the user invokes affected CLI commands")
def when_user_invokes_affected_commands(
    cli_ctx: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]

    runs["malformed_config"] = _run_cli(["consolidate", "--compact"], capsys)
    cli_ctx["config_file"].write_text("{}", encoding="utf-8")
    runs["bad_utf8"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "test-nb",
            "--source-file",
            str(cli_ctx["bad_utf8_file"]),
        ],
        capsys,
    )
    runs["traversal_compact"] = _run_cli(
        [
            "consolidate",
            "--notebook-name",
            "../../../etc/passwd",
            "--compact",
            "--replace-in-place",
            "--confirm",
        ],
        capsys,
    )
    monkeypatch.setattr(
        ResourceRecommendationEngine,
        "recommend_resources",
        lambda *_args, **_kwargs: [
            ResourceRecommendation(
                url="https://example.org/caffe",
                title="Caff\u00e9 \u2014 Guide",
                snippet="Summary",
                relevance_score=0.95,
                auto_approved=True,
                source="web",
            )
        ],
    )
    runs["non_ascii_recommend"] = _run_cli(
        ["recommend", "--source-file", str(cli_ctx["non_ascii_file"])],
        capsys,
    )


@then(
    "the CLI exits cleanly with exit code 1, prints ASCII-safe [ERROR] to stderr, "
    "and raises zero unhandled exceptions"
)
def then_cli_exits_cleanly_on_errors(cli_ctx: dict[str, Any]) -> None:
    runs: dict[str, tuple[int, str, str]] = cli_ctx["runs"]

    code1, _out1, err1 = runs["malformed_config"]
    assert code1 == 1
    assert "[ERROR] Invalid configuration" in err1

    code2, _out2, err2 = runs["bad_utf8"]
    assert code2 == 1
    assert "[ERROR]" in err2
    assert "Failed to read input file" in err2

    code3, _out3, err3 = runs["traversal_compact"]
    assert code3 == 1
    assert "[ERROR]" in err3
    assert "Path traversal detected" in err3 or "invalid" in err3.lower()

    code4, out4, _err4 = runs["non_ascii_recommend"]
    assert code4 == 0
    assert out4.isascii()
    assert "Caff? ? Guide" in out4
