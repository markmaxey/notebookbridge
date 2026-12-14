# Feature 25.2: Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire [VisualSetupWizard](../../../src/notebookbridge/gui/bookmark_wizard.py), `BookmarkImporter`, [PresetLibrary](../../../src/notebookbridge/presets/library.py), [ViralityShareEngine](../../../src/notebookbridge/presets/virality.py), [EncryptedVault](../../../src/notebookbridge/presets/encrypted_vault.py), [CloudSyncGateway](../../../src/notebookbridge/adapters/cloud_sync.py), custom `state_dir`/`downloads_dir` selection, and 1-Click Zero-PII Config into the **Setup & Presets** workspace ([src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py)), and verify all 6 scenarios via unmocked Flet `1.1.4` control-tree BDD tests.

**Architecture:** Fix `VisualSetupWizard.advance_visual_step()` and copy in [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py) (plus [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature)), then upgrade [SetupPresetsWorkspace](../../../src/notebookbridge/gui/workspaces/setup_presets.py) across its three Flet `1.1.4` tabs (**Setup Wizard**, **Bookmarks & Presets**, **Team Vault & Accounts**) backed by shared [GuiWorkspaceState](../../../src/notebookbridge/gui/state.py) and `ft.FilePicker` attached to `page.services`.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `cryptography` (`EncryptedVault`), `beautifulsoup4` (`BookmarkImporter`), `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) (Feature 25.2, Section 3.2, Section 4.2) and [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md) (PM-2, PM-8, PM-9).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`). Python 3.11+ idioms (`pathlib`, `X | Y`, built-in generics).
- **BDD Mandate:** All tests MUST use Gherkin `.feature` files ([tests/features/75_gui_setup_presets_vault.feature](../../../tests/features/75_gui_setup_presets_vault.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py)) with real Flet `Session`/`InMemoryConnection`/`Page` control trees (no `MagicMock` `Page`).
- **Flet `1.1.4` APIs:** Use `ft.Tabs(length=..., content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `field.error`, `ft.FilePicker` on `page.services` paired with explicit `ft.TextField` inputs, and `ft.Dropdown.on_select` inspecting `e.data` / `e.control.value`.
- **Backwards Compatibility:** Preserve `"1-Click Zero-PII Config"` and `"Activate Account Profile"` button labels expected by [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py) and existing `BookmarkImporter` / `VisualSetupWizard` behaviors expected by [tests/step_defs/test_layer11_4_bookmark_wizard.py](../../../tests/step_defs/test_layer11_4_bookmark_wizard.py).

## Review Focus

1. **Full Wizard Step Validation (`PM-8`):** `VisualSetupWizard.advance_visual_step()` must validate `WizardStep.ACCOUNT_CREDENTIALS`, `WizardStep.STATE_STORAGE`, and `WizardStep.HEALTH_PREFLIGHT`, returning `False` on invalid email, non-writable storage directory, or failed disk preflight.
2. **Cross-Workspace State Synchronization (`PM-9`):** Completing the Setup Wizard or 1-Click Zero-PII Config must synchronize `state_dir`, `downloads_dir`, and `active_profile` to `GuiWorkspaceState` and `app.update_config_override("state_dir", ...)`.
3. **Deduplicated HTTP/HTTPS Bookmark Ingestion (`PM-9`):** Importing Netscape HTML and Chrome JSON bookmark files must use `BookmarkImporter` and merge only HTTP/HTTPS URLs into `GuiWorkspaceState.candidate_sources` via `merge_candidates()` without duplicates.
4. **Preset Virality, Encrypted Vault RBAC & Multi-Account Isolation:** `ViralityShareEngine` must emit a decodable share URL and Markdown badge snippet; `EncryptedVault` must encrypt/decrypt with passphrase and enforce RBAC role metadata; `CloudSyncGateway` must register, list, and switch active account profiles cleanly.

---

### Task 1: Fix `VisualSetupWizard` Validation & NotebookBridge Branding Copy

**Files:**
- Modify: [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py)
- Modify: [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature)

**Interfaces:**
- `VisualSetupWizard`:
  - `last_validation_error: str`
  - `advance_visual_step() -> bool` validates `WizardStep.ACCOUNT_CREDENTIALS`, `WizardStep.STATE_STORAGE`, and `WizardStep.HEALTH_PREFLIGHT` via `self.validate_current_step()` and updates `progress_percent`.
  - `previous_visual_step() -> bool` moves back across `VisualStep` values and keeps `current_step` and `progress_percent` synchronized.
  - `_instructions` copy uses `"NotebookBridge"` branding (`"Welcome to NotebookBridge! Click 'Next' to begin step-by-step installation."`).

- [ ] **Step 1: Update `layer11_4_bookmark_wizard.feature` branding expectation**

Update line 58 of [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature) from `"Welcome to NotebookLM!"` to `"Welcome to NotebookBridge!"`.

- [ ] **Step 2: Run existing bookmark wizard test to verify red failure**

Run: `uv run pytest tests/step_defs/test_layer11_4_bookmark_wizard.py --no-cov -v`
Expected: FAIL asserting `"Welcome to NotebookBridge!"` in instructions.

- [ ] **Step 3: Update `VisualSetupWizard` in `src/notebookbridge/gui/bookmark_wizard.py`**

Update `_instructions` branding from `NotebookLM` to `NotebookBridge`. Update `advance_visual_step()` to validate `WizardStep.ACCOUNT_CREDENTIALS`, `WizardStep.STATE_STORAGE`, and `WizardStep.HEALTH_PREFLIGHT`, store `self.last_validation_error`, and update `self.set_progress(...)`. Add `previous_visual_step()` for Back navigation.

- [ ] **Step 4: Run tests and checks**

Run: `uv run pytest tests/step_defs/test_layer11_4_bookmark_wizard.py tests/step_defs/test_18_gui_wizard.py --no-cov -v && uv run ruff check src/notebookbridge/gui/bookmark_wizard.py && uv run ty check`
Expected: PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add src/notebookbridge/gui/bookmark_wizard.py tests/features/layer11_4_bookmark_wizard.feature
git commit -m "fix(cap25.2): validate all VisualSetupWizard steps and update NotebookBridge copy"
```

---

### Task 2: Write Failing BDD Feature & Step Definitions for Feature 25.2 (`75_gui_setup_presets_vault`)

**Files:**
- Create: [tests/features/75_gui_setup_presets_vault.feature](../../../tests/features/75_gui_setup_presets_vault.feature)
- Create: [tests/step_defs/test_75_gui_setup_presets_vault.py](../../../tests/step_defs/test_75_gui_setup_presets_vault.py)

**Scenarios (Cap 25 Spec Section 3.2):**
1. Completing step-by-step setup wizard with custom state and download directories
2. Generating 1-click zero-PII configuration profile from Setup workspace
3. Importing Netscape HTML and Chrome JSON bookmarks into queued sources
4. Selecting preset pipeline templates and generating share links
5. Exporting and importing encrypted team vault bundles with passphrase and RBAC role
6. Registering and switching active multi-account profiles in Setup workspace

- [ ] **Step 1: Create `tests/features/75_gui_setup_presets_vault.feature` with all 6 Cap 25 Spec Section 3.2 scenarios**
- [ ] **Step 2: Create `tests/step_defs/test_75_gui_setup_presets_vault.py` using real Flet `Session`/`InMemoryConnection`/`Page` control-tree traversal and widget callbacks (no `MagicMock` `Page`)**
- [ ] **Step 3: Run tests to verify expected failures against unimplemented workspace controls**

Run: `uv run pytest tests/step_defs/test_75_gui_setup_presets_vault.py --no-cov -v`
Expected: FAIL on missing wizard step controls, `BookmarkImporter` URL extraction, `ViralityShareEngine` share UI, `EncryptedVault` export/import controls, and `CloudSyncGateway` profile registration/switching.

---

### Task 3: Implement Full `SetupPresetsWorkspace` Wiring (`src/notebookbridge/gui/workspaces/setup_presets.py`)

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py)

**Interfaces & Wiring:**
- **Setup Wizard Tab:**
  - `VisualSetupWizard` step-by-step navigation (`Back`, `Next`, `Complete Setup`), live step label & `get_step_instructions()`, `ft.TextField`s for `Profile Name`, `Primary Email`, `State Directory`, `Downloads Directory`, `ft.FilePicker` browse buttons attached to `page.services`, `field.error` validation display, `Apply Setup Paths`, and `1-Click Zero-PII Config`.
  - Synchronizes `GuiWorkspaceState` (`state_dir`, `downloads_dir`, `active_profile`) and `app.update_config_override("state_dir", ...)` when `app` exposes it.
- **Bookmarks & Presets Tab:**
  - `BookmarkImporter` (`parse_html_bookmarks` / `parse_json_bookmarks` from file path + `ft.FilePicker` browse button) queuing HTTP/HTTPS bookmark URLs into `self.state.merge_candidates(...)` without duplicates.
  - `PresetLibrary` dropdown syncing `target_backend` to `self.state` & `app.update_config_override("target_backend", ...)`.
  - `ViralityShareEngine` `"Generate Share Link"` button rendering decodable share URL and Markdown badge snippet.
- **Team Vault & Accounts Tab:**
  - `EncryptedVault` (`export_vault_file`, `import_vault_file`) with vault file path (`ft.TextField` + optional `ft.FilePicker`), passphrase, vault owner, RBAC role (`viewer`/`editor`/`admin`), read-only toggle, decrypting preset config and enforcing RBAC metadata.
  - `CloudSyncGateway` (`register_profile`, `list_profiles`, `switch_active_profile`, optional `sync_archive_to_cloud` toggle & trigger) with `"Register Account Profile"` and `"Activate Account Profile"`.

- [ ] **Step 1: Implement all three tabs in `src/notebookbridge/gui/workspaces/setup_presets.py` using Flet `1.1.4` APIs**
- [ ] **Step 2: Run targeted Feature 25.2, Feature 25.1, Feature 25.1a, and Layer 11.4 tests**

Run:
```bash
uv run pytest tests/step_defs/test_75_gui_setup_presets_vault.py tests/step_defs/test_layer11_4_bookmark_wizard.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_74a_gui_state_pipeline.py --no-cov -v
```
Expected: All PASS.

- [ ] **Step 3: Run full quality gates (`ruff`, `ty`, full `pytest` with coverage >= 80%)**

Run:
```bash
uv run ruff check . && uv run ruff format --check . && uv run ty check && uv run pytest
```
Expected: All PASS with >= 80% coverage.

- [ ] **Step 4: Commit implementation and BDD tests cleanly on `feat/cap25-2-setup-presets-vault`**

```bash
git add src/notebookbridge/gui/workspaces/setup_presets.py tests/features/75_gui_setup_presets_vault.feature tests/step_defs/test_75_gui_setup_presets_vault.py
git commit -m "feat(cap25.2): wire SetupPresetsWorkspace with wizard, bookmarks, presets, vault, and multi-account sync"
```
