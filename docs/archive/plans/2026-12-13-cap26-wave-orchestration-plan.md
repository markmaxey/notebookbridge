# Capability 26 Wave Orchestration & Execution Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement each Feature plan task-by-task inside its isolated `git worktree` branch.

**Goal:** Deliver Capability 26 (Features 26.1–26.6) in dependency-ordered, zero-file-overlap parallel waves from isolated `git worktree` branches (`feat/cap26-*`) through clean trunk merges, annotated `feat/` tags, ADR 0009 status/SHA updates, and `./scripts/validate_all.sh`.

**Architecture:** Features are partitioned into three sequential waves so that no two concurrent worktrees touch any shared source, test, workflow, or documentation file. Each wave is implemented and verified via `subagent-driven-development` + `modern-python` + 100% Gherkin BDD, merged cleanly (`--no-ff`) to `master`, tagged (`feat/cap26-*`), and verified with `./scripts/validate_all.sh` before launching the next wave.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `flet-web>=1.1.4`, `playwright`, `fastapi`, `uvicorn`, `httpx`, `pip-audit`, `bandit`, `ruff`, `ty`, `pytest-bdd`, `pyinstaller`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)
**Pre-Mortem:** [docs/superpowers/specs/2026-12-13-cap26-pre-mortem-audit.md](../specs/2026-12-13-cap26-pre-mortem-audit.md)
**Goldfish Review:** [docs/superpowers/specs/2026-12-13-cap26-goldfish-review-report.md](../specs/2026-12-13-cap26-goldfish-review-report.md)

---

## Wave Topology & Strict File-Ownership Partition

### Wave 1 (3 Concurrent Worktrees — Disjoint File Scopes)

| Feature | Branch & Worktree Path | Implementation Plan | Exclusive File Ownership |
| :---: | :--- | :--- | :--- |
| **26.1** | `feat/cap26-1-gui-production-parity-ux` (`../NotebookLM-cap26-1`) | [2026-12-13-cap26-1-gui-production-parity-ux.md](2026-12-13-cap26-1-gui-production-parity-ux.md) | `src/notebookbridge/domain/protocols.py`, `src/notebookbridge/adapters/playwright_gateway.py` (auth/session/close/audio download), `src/notebookbridge/cli/__init__.py`, `src/notebookbridge/gui/targets.py` (new), `src/notebookbridge/utils/packaging.py`, `packaging/notebookbridge.spec`, `src/notebookbridge/gui/universal_app.py`, `src/notebookbridge/gui/pipeline.py`, `src/notebookbridge/gui/web_dashboard.py`, `src/notebookbridge/gui/workspaces/_base.py`, `src/notebookbridge/gui/workspaces/setup_presets.py`, `src/notebookbridge/gui/workspaces/sources_discovery.py` (`Browse Scan Dir`), `src/notebookbridge/gui/workspaces/monitor_extract.py`, `src/notebookbridge/gui/workspaces/state_diagnostics.py`, `tests/e2e/gui/conftest.py`, `tests/step_defs/test_74_gui_6workspace_web_dashboard.py`, `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py`, `tests/features/81_gui_production_parity_ux.feature`, `tests/step_defs/test_81_gui_production_parity_ux.py` |
| **26.3** | `feat/cap26-3-security-live-gates` (`../NotebookLM-cap26-3`) | [2026-12-13-cap26-3-security-live-gates.md](2026-12-13-cap26-3-security-live-gates.md) | `src/notebookbridge/services/ci_security_gate.py`, `src/notebookbridge/services/cve_audit_service.py`, `src/notebookbridge/services/ast_security_service.py`, `scripts/validate_all.sh`, `.github/workflows/ci.yml` (Step 6 real scan), `tests/e2e/smoke/test_notebooklm_live_probe.py`, `tests/e2e/smoke/test_published_packages_probe.py` (version resolution), `tests/features/83_validate_all_security_live_gates.feature`, `tests/step_defs/test_83_validate_all_security_live_gates.py` |
| **26.4** | `feat/cap26-4-transitive-sbom` (`../NotebookLM-cap26-4`) | [2026-12-13-cap26-4-transitive-sbom.md](2026-12-13-cap26-4-transitive-sbom.md) | `src/notebookbridge/packaging/sbom.py`, `tests/features/84_transitive_sbom_generator.feature`, `tests/step_defs/test_84_transitive_sbom_generator.py` |

**Wave 1 Merge & Gate:**
1. Merge `feat/cap26-3-security-live-gates`, `feat/cap26-4-transitive-sbom`, and `feat/cap26-1-gui-production-parity-ux` (`--no-ff`) into `master`.
2. Tag `feat/cap26-3-security-live-gates`, `feat/cap26-4-transitive-sbom`, `feat/cap26-1-gui-production-parity-ux`.
3. Run `./scripts/validate_all.sh`, update [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) statuses/SHAs, and remove Wave 1 worktrees.

---

### Wave 2 (2 Concurrent Worktrees — Disjoint File Scopes, Depends on Wave 1)

| Feature | Branch & Worktree Path | Implementation Plan | Exclusive File Ownership |
| :---: | :--- | :--- | :--- |
| **26.5** | `feat/cap26-5-affinity-docs-semver-mermaid` (`../NotebookLM-cap26-5`) | [2026-12-13-cap26-5-affinity-docs-semver-mermaid.md](2026-12-13-cap26-5-affinity-docs-semver-mermaid.md) | `src/notebookbridge/adapters/ocr_engine.py`, `src/notebookbridge/gui/help_linker.py`, `scripts/sync_version.py`, `README.md`, `docs/USER_GUIDE.md`, `docs/ACCEPTANCE_TESTING.md`, `CHANGELOG.md`, `GLOSSARY.md`, `docs/adr/0009-wsjf-feature-prioritization-matrix.md` (OpenCV->Pillow cleanup), `docs/architecture/*.md`, `tests/test_readme_rebranding.py` (temporary version check alignment if `2.3.0` removed prior to 26.2), `tests/features/85_affinity_docs_semver_mermaid.feature`, `tests/step_defs/test_85_affinity_docs_semver_mermaid.py` |
| **26.6** | `feat/cap26-6-media-stt-passthrough` (`../NotebookLM-cap26-6`) | [2026-12-13-cap26-6-media-stt-passthrough.md](2026-12-13-cap26-6-media-stt-passthrough.md) | `pyproject.toml`, `uv.lock`, `src/notebookbridge/services/audio_downloader.py`, `src/notebookbridge/adapters/playwright_gateway.py` (`upload_media_source`), `src/notebookbridge/gui/workspaces/sources_discovery.py` (`passthrough_enabled`), `tests/step_defs/test_46_audio_stt_fallback.py`, `tests/features/86_media_stt_google_passthrough.feature`, `tests/step_defs/test_86_media_stt_google_passthrough.py` |

**Wave 2 Merge & Gate:**
1. Merge `feat/cap26-5-affinity-docs-semver-mermaid` and `feat/cap26-6-media-stt-passthrough` (`--no-ff`) into `master`.
2. Tag `feat/cap26-5-affinity-docs-semver-mermaid` and `feat/cap26-6-media-stt-passthrough`.
3. Run `./scripts/validate_all.sh`, update [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) statuses/SHAs, and remove Wave 2 worktrees.

---

### Wave 3 (1 Sequential Worktree — Final BDD Consolidation, Full E2E & 3-OS CI, Depends on Waves 1 & 2)

| Feature | Branch & Worktree Path | Implementation Plan | Exclusive File Ownership |
| :---: | :--- | :--- | :--- |
| **26.2** | `feat/cap26-2-bdd-e2e-3os-ci` (`../NotebookLM-cap26-2`) | [2026-12-13-cap26-2-bdd-e2e-3os-ci.md](2026-12-13-cap26-2-bdd-e2e-3os-ci.md) | All 14 standalone non-BDD test files (migrated/retired), all 9 mixed `tests/step_defs/*.py` files + their `.feature` files, `scripts/sync_version.py` & `AGENTS.md` (retarget `tests/test_version.py` -> `tests/step_defs/test_82a_packaging_ci_version_bdd.py`), `tests/features/82a_packaging_ci_version_bdd.feature`, `tests/step_defs/test_82a_packaging_ci_version_bdd.py`, `tests/features/82b_smoke_fixtures_and_package_probes.feature`, `tests/e2e/gui/test_82_gui_full_matrix_e2e.py` (or `test_80_gui_playwright_browser_e2e.py`), `.github/workflows/ci.yml` (3-OS matrix + PyInstaller startup smoke), `tests/features/82_bdd_compliance_cross_platform_gui_e2e.feature`, `tests/step_defs/test_82_bdd_compliance_cross_platform_gui_e2e.py`, `docs/adr/0009-wsjf-feature-prioritization-matrix.md` (Traceability Matrix update for newly migrated scenarios) |

**Wave 3 Merge & Capability 26 Release Close:**
1. Merge `feat/cap26-2-bdd-e2e-3os-ci` (`--no-ff`) into `master` and tag `feat/cap26-2-bdd-e2e-3os-ci`.
2. Perform Capability 26 release sync (`v3.4.0`) via `scripts/sync_version.py --apply` + `uv sync --all-groups`, update [docs/architecture/](../../architecture/) via `smart-docs` + `validate-mermaid`, update [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) Capability 26 status to `Completed`, run full `./scripts/validate_all.sh`, tag `v3.4.0`, and push `master --follow-tags`.
