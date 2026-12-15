# Stage B Pre-Mortem Fragility Audit: Capabilities 30 & 31

**Date:** 2026-12-14
**Scope:** Existing `src/notebookbridge/` modules (`domain/`, `services/`, `adapters/`, `extractors/`, `gui/`) touched by Capability 30 and Capability 31.

## Table of Contents

- [1. Fragility Risk Matrix](#1-fragility-risk-matrix)
- [2. Critical & High Hardening Invariants](#2-critical--high-hardening-invariants)
- [3. Verified Tech Debt Entry Points (`TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022`)](#3-verified-tech-debt-entry-points-td-001-td-002-td-003-td-021-td-022)

## 1. Fragility Risk Matrix

| Risk ID | Target Module(s) | Severity | Failure Mode | Required Mitigation |
| :--- | :--- | :---: | :--- | :--- |
| **FR-01** | [domain/state.py](../../../src/notebookbridge/domain/state.py), [atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py) | Critical | Missing `logical_hash` & dropped `url` (`TD-022`); Windows `Path.replace()` `PermissionError`; Windows vs. POSIX `source_id` key mismatch | Add optional `logical_hash` and `url` with legacy backfill on load; retry transient Windows `PermissionError`; normalize path keys |
| **FR-02** | [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py) | Critical | Global hash check skips unrelated identical files; no version family detection or periodic report guard | Scope logical/raw hash checks by `source_id`/URL/stem; add strict annual/quarterly exemption and lineage version replacement |
| **FR-03** | [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py), [notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py), [pipeline.py](../../../src/notebookbridge/gui/pipeline.py) | Critical | Remote deletion before verified bundle upload risks data loss; partial bundle upload leaves state desynced | Enforce local backup -> Phase 1 upload all compacted bundles -> Phase 2 prune obsolete remote sources only on 100% upload success |
| **FR-04** | [domain/protocols.py](../../../src/notebookbridge/domain/protocols.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) | High | Missing `list_notebooks()` / `list_sources()`; DOM changes crash GUI; non-text sources fail compaction | Add protocol methods with fallback selectors, catch `InterfaceDriftError` cleanly in GUI, and preserve `unextractable` sources untouched |
| **FR-05** | [process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py) | High | Merging notebooks into an existing/source destination name causes self-overwrite | Validate destination name against source notebooks and live notebook inventory; suggest collision-safe default |
| **FR-06** | [subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py) | High | Timed-out subprocesses orphan child Chromium / [Tesseract](https://github.com/tesseract-ocr/tesseract) trees on Windows & Linux | Terminate process groups (`start_new_session` + `os.killpg` on POSIX, `taskkill /F /T /PID` on Windows) |
| **FR-07** | [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) | High | Native desktop [Flet](https://flet.dev) launch crashes on WSL/Linux without `DISPLAY` or `WAYLAND_DISPLAY` | Detect missing display / headless WSL and fall back to `--web` mode with clear status output |
| **FR-08** | [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) | Medium | Standard Windows [Tesseract](https://github.com/tesseract-ocr/tesseract) installation path is not on `PATH` | Probe standard Windows install paths (`Program Files`, `Program Files (x86)`, `LOCALAPPDATA`) |
| **FR-09** | [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) | Medium | Hardcoded `~/.config/notebooklm/playwright` breaks Windows conventions and risks WSL/Windows Chromium DB corruption | Use OS-native profile directories with legacy fallback and warn/block cross-OS WSL `/mnt/*` profile sharing |
| **FR-10** | `os_scheduler.py` (`31.4`), [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) | High | `crontab` is absent on Windows and `cron` daemon is inactive by default on WSL2; overwriting `crontab` risks wiping existing user jobs | Dispatch per-OS (`crontab` with `# BEGIN/END NOTEBOOKBRIDGE` marker block on Linux, `launchd` plist on macOS, `schtasks` on Windows), probe `cron` daemon status on WSL, and guard commands with `SubprocessGuard` |

## 2. Critical & High Hardening Invariants

1. **Backward-Compatible State & Atomic Windows Writes:** `StateEntry` and `SourceState` preserve `content_hash`, `logical_hash`, `notebooklm_id`, `last_synced_at`, and `url`. Legacy `state.json` entries missing `logical_hash` or `url` load cleanly and backfill `logical_hash` on next save.
2. **Two-Phase Mutation-Triggered Compaction:** Any source add, version replacement, or delete triggers compaction and under-capacity bundle re-packing. Existing remote bundles remain untouched if any replacement upload fails.
3. **Strict Periodic Report Exemption:** Any document matching annual/quarterly report patterns (`Q[1-4]`, `quarterly`, `annual`, `FY\d{2,4}`, `10-K`, `10-Q`, `year[- ]end`) is excluded from automatic version replacement; out-of-order older versions are skipped as `SUPERSEDED_OLDER`.

## 3. Verified Tech Debt Entry Points (`TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022`)

- **`TD-001`** ([parsers.py](../../../src/notebookbridge/extractors/parsers.py#L198-L201)): Fallback to [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) `soup.get_text(separator="\n", strip=True)` when `clean_html_to_markdown()` returns empty/whitespace.
- **`TD-002`** ([parsers.py](../../../src/notebookbridge/extractors/parsers.py#L294)): Return `(text, "")` for non-heading paragraphs in `_format_docx_paragraph()` so leading body text never populates `first_heading`.
- **`TD-003`** ([wizard.py](../../../src/notebookbridge/gui/wizard.py#L259-L268)): Explicitly clear `self.secondary_email = ""` in `generate_zero_pii_config()`.
- **`TD-021`** ([tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py#L162-L168)): Replace `time.sleep(0.02)` polling loop with pause-aware `self._stop_event.wait(timeout=...)`.
- **`TD-022`** ([atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py#L37-L62)): Persist and reload optional `url` field on `StateEntry`.
