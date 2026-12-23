# EGM Design Specification: Capability 44 — Windows Signed `.msi` Packaging, Daily Update Checker, macOS Notarization & CI Parity

**Date:** 2026-12-23
**Status:** Stage C Draft (Docs-Only Review PR on `docs/cap43-44-review`)
**WSJF Matrix:** [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & User Stories](#features--user-stories)
- [Live CI Root-Cause Diagnostics (macOS Runner Starvation)](#live-ci-root-cause-diagnostics-macos-runner-starvation)
- [Flow Diagram](#flow-diagram)
- [Module Boundaries & Implementation Contracts](#module-boundaries--implementation-contracts)
- [Test Fidelity Policy](#test-fidelity-policy)
- [Gherkin Traceability Matrix](#gherkin-traceability-matrix)
- [Automated Verification & Static Gates](#automated-verification--static-gates)

## Capability Definition & Acceptance Criteria

- **Capability 44:** *Windows Signed `.msi` Packaging, Daily Update Checker, macOS Notarization & CI Parity*
- **Capability AC:** *Windows releases compile a per-user WiX `.msi` with `MajorUpgrade` and optional Authenticode signing verified by `signtool verify /pa`, desktop clients perform a daily SHA-256-verified GitHub Releases update check before offering `msiexec /passive`, macOS releases enforce `notarytool` + `stapler` when credentials are configured, and `macos-15-intel` serves as the primary macOS runner with arm64 `macos-latest` isolated as best-effort so queue starvation never turns releases red.*

## Features & User Stories

| Feature | Feature AC | Gherkin Feature File | Status |
| :--- | :--- | :--- | :--- |
| **44.1** Compiled Windows `.msi` (WiX `MajorUpgrade`) + SignPath.io Foundation & `signtool verify /pa` | Extend [desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py) and [release.yml](../../../.github/workflows/release.yml) to compile a per-user `.msi` (no admin UAC required) with WiX `MajorUpgrade`, Start Menu and optional Desktop shortcuts via `wix` / `candle`+`light` on `windows-latest`, configure SignPath.io Foundation signing with a strict `signtool verify /pa` gate when signing secrets are active, and run a packaging-only install/upgrade/uninstall lifecycle gate on `windows-latest` | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | Planned |
| **44.2** Daily GitHub Releases Update Checker | Add `[Planned]` `src/notebookbridge/services/update_checker.py` and a GUI banner/dialog hook building on PR #29's `v{__version__}` status-bar footer in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py); check GitHub Releases daily via injected HTTP client & clock, ignore equal/downgrade/offline/403 responses, verify SHA-256 before offering upgrade, and reject tampered or truncated `.msi` downloads prior to launching `msiexec /i <path> /passive` | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | Planned |
| **44.3** macOS `notarytool`, Runner Parity Tests & Windows E2E Teardown | Extend [release.yml](../../../.github/workflows/release.yml) and [ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml) to run `xcrun notarytool submit --wait` + `xcrun stapler staple` strictly when Apple credentials exist (explicit skip log otherwise), promote `macos-15-intel` to primary macOS runner while isolating arm64 `macos-latest` as optional/scheduled best-effort, add a `concurrency` group to `ci_macos_nightly.yml`, enforce workflow YAML invariants via parity tests, and harden `_terminate_subprocess` in [conftest.py](../../../tests/e2e/gui/conftest.py) with `taskkill /T /F /PID <pid>` on Windows | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | Planned |

### User Stories

- **US-44.1.1:** As a Windows desktop user without administrator rights, I want to install and upgrade NotebookBridge via a per-user `.msi` with Start Menu (and optional Desktop) shortcuts so I never encounter UAC elevation prompts or duplicate installed versions.
- **US-44.1.2:** As a release maintainer, I want `windows-latest` builds to sign binaries via SignPath.io Foundation and enforce `signtool verify /pa` whenever signing secrets are configured, while skipping cleanly on unsigned forks and PRs.
- **US-44.2.1:** As a desktop user, I want the app to check GitHub Releases once per day in the background and show an unobtrusive upgrade banner when a newer semver release exists, without disrupting offline work or failing on HTTP 403 rate limits.
- **US-44.2.2:** As a security-conscious user, I want every downloaded `.msi` verified against its published SHA-256 digest before `msiexec /passive` is allowed to launch, rejecting tampered or truncated files automatically.
- **US-44.3.1:** As a release maintainer, I want macOS builds to run `xcrun notarytool submit --wait` and `xcrun stapler staple` strictly when Apple Developer credentials are configured, and log an explicit skip otherwise so fork/PR builds remain green.
- **US-44.3.2:** As a CI maintainer, I want `macos-15-intel` as the primary macOS runner with arm64 `macos-latest` isolated as optional best-effort and a `concurrency` group on `ci_macos_nightly.yml` so runner-acquisition timeouts never mark releases as `failure`.
- **US-44.3.3:** As a CI maintainer, I want Windows E2E teardown in [conftest.py](../../../tests/e2e/gui/conftest.py) to terminate the full subprocess tree via `taskkill /T /F /PID <pid>` so timed-out runs leave no orphaned `notebookbridge.exe` or `msedge.exe` child processes.

## Live CI Root-Cause Diagnostics (macOS Runner Starvation)

Evidence gathered from live [GitHub Actions](https://github.com/features/actions) API artifacts explains the recurring macOS cancellation pattern (infrastructure starvation, not a code defect):

- **Nightly workflow evidence (`job 158548520338`, `run 51322334607` in [ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml)):**
  - `startedAt: 2026-12-23T11:35:43Z`, `completedAt: 2026-12-23T11:50:45Z` (**15m02s**), `steps: []`, `conclusion: cancelled`.
  - GitHub annotations reported: `"The job was not acquired by Runner of type hosted even after multiple attempts"` and `"Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times."`
- **Historical pattern:**
  - [ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml): runs `51322334607` (Dec 23) and `51086167477` (Dec 22) both cancelled on `macos-latest` (arm64) at **15m02s** with `steps: []`. Meanwhile `macos-15-intel` acquired within **3–8s** every time (succeeded Dec 19 `50489813759`; ran full suite Dec 20–22).
  - [release.yml](../../../.github/workflows/release.yml): runs `51241482921` (`v3.12.1`), `50065561413` (`v3.9.0`), `49785661116` (`v3.8.0`), and `49592177101` (`v3.7.0`) all saw `macos-latest` cancel at **15m02s** with `steps: []`, while `macos-15-intel`, `windows-latest`, `ubuntu-latest`, wheel/SBOM, and `publish-release` all succeeded.
- **Amplifying workflow defects:**
  1. **Default runner choice:** `macos-latest` resolves to capacity-starved arm64 runners; `timeout-minutes` cannot bypass GitHub's internal 15m02s runner-acquisition timeout.
  2. **Overall release conclusion:** Even with `continue-on-error: true` on `build-macos-executable` and `if: always() && ...` on `publish-release`, a `cancelled` matrix entry still marks the overall [release.yml](../../../.github/workflows/release.yml) run conclusion as `failure`.
  3. **Missing `concurrency` group:** [ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml) lacks a `concurrency` group (`group: macos-nightly-${{ github.ref }}`, `cancel-in-progress: true`) for overlapping dispatch hygiene.

## Flow Diagram

The following [Mermaid](https://mermaid.js.org) flow describes the end-to-end Cap 44 release packaging, signing, notarization, and verified client auto-update pipeline:

```mermaid
flowchart TD
    subgraph WIN["Windows Release Packaging (windows-latest)"]
        W1[Build PyInstaller --onedir binary] --> W2[Generate per-user WiX .wxs with MajorUpgrade]
        W2 --> W3[Compile .msi via wix / candle+light]
        W3 --> W4{Signing secrets active?}
        W4 -->|Yes| W5[Sign via SignPath.io Foundation]
        W5 --> W6[Run signtool verify /pa gate]
        W4 -->|No| W7[Log explicit skip message]
        W6 --> W8[Packaging-only install-upgrade-uninstall gate]
        W7 --> W9[Upload release_assets artifacts]
        W8 --> W9
    end

    subgraph MAC["macOS Release Packaging"]
        M1[Primary runner: macos-15-intel] --> M2[Build PyInstaller bundle & DMG]
        M2 --> M3{Apple credentials configured?}
        M3 -->|Yes| M4[codesign + xcrun notarytool submit --wait]
        M4 --> M5[xcrun stapler staple strict gate]
        M3 -->|No| M6[Log explicit skip notice]
        M5 --> M7[Upload macOS x86_64 artifact]
        M6 --> M7
        M8[Optional isolated arm64 macos-latest best-effort] -.->|Non-blocking| M9[Never marks release failure]
    end

    subgraph UPD["Client Daily Update Checker (Planned)"]
        U1[Injected clock >= 24h since update_state.json check] --> U2[Query GitHub Releases API]
        U2 --> U3{Newer semver than v__version__?}
        U3 -->|No or offline or 403| U4[Ignore cleanly and keep running]
        U3 -->|Yes| U5[Download .msi & SHA-256 manifest]
        U5 --> U6{SHA-256 matches & non-truncated?}
        U6 -->|No| U7[Delete partial file & reject upgrade]
        U6 -->|Yes| U8[Offer banner & launch msiexec /i /passive]
    end

    W9 --> GH[GitHub Releases publish-release]
    M7 --> GH
    GH --> U2
```

## Module Boundaries & Implementation Contracts

- **Windows Installer Generator — [src/notebookbridge/gui/desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py) (`44.1`):**
  - Existing `generate_wix_msi_spec()` currently emits `InstallScope="perMachine"` under `ProgramFilesFolder` with only a `DesktopFolder` shortcut and no `<MajorUpgrade>` element.
  - Extend `WixMsiConfig` and `generate_wix_msi_spec()` to default to `InstallScope="perUser"`, install under `LocalAppDataFolder`, emit `<MajorUpgrade DowngradeErrorMessage="..." />` keyed by `UpgradeCode`, use `Id="*"` for versioned `Product` builds, and include a Start Menu shortcut (`ProgramMenuFolder`) plus an optional `DesktopFolder` shortcut.
  - Keep existing default/parameterized callers backwards-compatible via explicit keyword options (e.g., `include_desktop_shortcut: bool = True`, `install_scope: str = "perUser"`).
- **Windows Release Signing & Lifecycle Gate — [.github/workflows/release.yml](../../../.github/workflows/release.yml) (`44.1`):**
  - Build the frozen bundle with [PyInstaller](https://pyinstaller.org), compile the generated `.wxs` into a `.msi` using `wix` / `candle`+`light` on `windows-latest`.
  - Integrate SignPath.io Foundation signing configuration target alongside the existing optional `WINDOWS_SIGNING_CERT_B64` / `WINDOWS_SIGNING_CERT_PASSWORD` step (`Sign Windows Binaries (Optional)`), and enforce `signtool verify /pa` on both the `.exe` and `.msi` whenever signing secrets are active.
  - When signing secrets are absent, emit an explicit skip log and continue packaging so forks and unconfigured dispatches pass cleanly.
  - Execute the `.msi` install-upgrade-uninstall lifecycle gate (`msiexec` per-user install `vN`, `MajorUpgrade` to `vN+1`, clean uninstall) strictly in the packaging workflow on `windows-latest` (never on every PR unit run).
- **Daily Update Checker — `src/notebookbridge/services/update_checker.py` `[Planned]` & [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`44.2`):**
  - `src/notebookbridge/services/update_checker.py` does not yet exist on this branch and will be implemented in Stage D.
  - Accept injected `http_client` and `clock: Callable[[], float]` dependencies so unit/service tests run deterministically without real sleeps or network I/O.
  - Persist lightweight daily check timestamp/metadata in `update_state.json` (runtime state artifact under the user state directory); reuse cached results when `< 24h` has elapsed.
  - Parse semver tags strictly; ignore equal/downgrade tags, HTTP 403 rate limits, offline/network errors, and corrupt JSON without raising fatal errors or corrupting `update_state.json`.
  - Download the target `.msi`/archive to a temp path, compute its SHA-256 digest, compare against the release checksum manifest, and **delete and reject** any mismatched or truncated file.
  - Expose `build_windows_upgrade_command(verified_path)` returning `["msiexec", "/i", str(verified_path), "/passive"]` **only** after verification succeeds; raise a verification error otherwise.
  - Hook a non-blocking [Flet](https://flet.dev) banner/dialog into the `v{__version__}` status-bar footer introduced in PR #29 inside [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (avoid duplicating version display logic).
- **macOS Notarization & Runner Parity — [.github/workflows/release.yml](../../../.github/workflows/release.yml) & [.github/workflows/ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml) (`44.3`):**
  - Keep existing `build-macos-executable` naming conventions for `notebookbridge-macos-x86_64` and `notebookbridge-macos-arm64` artifacts while promoting `macos-15-intel` to the primary macOS runner in `ci_macos_nightly.yml` and `release.yml`, and isolating arm64 `macos-latest` into an optional/scheduled best-effort workflow or gated job so cancellations never turn `release.yml` into `failure`. (Per PR #30 `e25a3e5`, the on-demand `workflow_dispatch` `macos-ci` job in [ci.yml](../../../.github/workflows/ci.yml) intentionally remains on `macos-latest` with `continue-on-error: true` to preserve the existing contract test in `test_bdd_compliance_cross_platform_gui_e2e.py`.)
  - When `APPLE_DEVELOPER_ID` and notarytool secrets are configured, run `codesign --force --deep --options runtime`, `xcrun notarytool submit --wait`, and `xcrun stapler staple` strictly (failing on non-zero exit). When absent, print an explicit skip notice and proceed to unsigned archive packaging.
  - Add `concurrency: { group: macos-nightly-${{ github.ref }}, cancel-in-progress: true }` to [ci_macos_nightly.yml](../../../.github/workflows/ci_macos_nightly.yml).
  - Extend existing workflow parity test suites ([test_macos_nightly_ci_workflow.py](../../../tests/step_defs/packaging_ci/test_macos_nightly_ci_workflow.py) and [test_macos_nightly_smoke_path.py](../../../tests/step_defs/packaging_ci/test_macos_nightly_smoke_path.py)) to lock runner labels, concurrency, best-effort isolation, artifact names, and startup smoke checks.
  - Harden `_terminate_subprocess` in [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) (Stage D scope updated from Session B): on Windows (where `os.killpg` is unavailable), escalate via `taskkill /T /F /PID <pid>` so terminating the `uv` wrapper also cleans up child `notebookbridge.exe` and `msedge.exe` processes.

## Test Fidelity Policy

Per the Cap 43/44 coordination plan, tests for Capability 44 explicitly adopt or skip the following strategies:

- **Adopted:**
  - **#1 (Real UI entry points via stable selectors):** GUI update-banner checks interact with real Flet semantic controls / accessible labels rather than calling private handlers directly.
  - **#3 (Fast service failure matrix + focused E2E):** Exhaustive semver, offline, 403 rate-limit, corrupt JSON, SHA-256 mismatch, truncation, and `msiexec` command-construction checks run in fast service-level [pytest](https://docs.pytest.org) / [pytest-bdd](https://pytest-bdd.readthedocs.io) tests; GUI E2E covers the focused banner entry-point flow.
  - **#4 (Packaging-only frozen binary/`.msi` gate):** Full frozen PyInstaller binary and `.msi` install/upgrade/uninstall lifecycle checks execute in packaging CI on `windows-latest`, not on every PR unit run.
  - **#8 (Red-before-green):** Every Stage D task writes its `.feature` + `@scenario` test first and confirms red before implementing production code.
- **Skipped:**
  - **#5 (Live canary / HAR replay):** No live external GitHub Releases canary tests in unit CI.
  - **#6 (Screenshot pixel diffs):** Existing strict visual snapshot gate remains separate; Cap 44 adds no new pixel-diff assertions.
  - **#7 (Broad `sys.platform` monkeypatching):** Real OS/runner behavior runs in CI matrix jobs; platform adapters use explicit dependency injection instead of monkeypatching `sys.platform`.

## Gherkin Traceability Matrix

| Feature | `.feature` File | Exact `Scenario:` Title |
| :--- | :--- | :--- |
| **44.1** | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | `Generate per-user WiX .wxs manifest with MajorUpgrade and shortcuts` |
| **44.1** | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | `Enforce signtool verify /pa gate when signing secrets are configured` |
| **44.1** | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | `Skip Authenticode signing gracefully when signing secrets are absent` |
| **44.1** | [cap44_windows_msi_and_signing.feature](../../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | `Verify .msi install, upgrade, and uninstall lifecycle in packaging CI` |
| **44.2** | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | `Detect newer semver release once per day using injected clock and HTTP client` |
| **44.2** | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | `Ignore equal or downgrade releases and handle offline or 403 rate-limited responses` |
| **44.2** | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | `Reject downloaded installer when SHA-256 checksum mismatches or file is truncated` |
| **44.2** | [cap44_daily_update_checker.feature](../../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | `Construct Windows msiexec /passive upgrade command only after SHA-256 verification` |
| **44.3** | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | `Promote macos-15-intel as primary runner and isolate arm64 macos-latest best-effort job` |
| **44.3** | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | `Skip macOS notarytool submission gracefully when Apple credentials are absent` |
| **44.3** | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | `Run notarytool submit and stapler staple strictly when release credentials exist` |
| **44.3** | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | `Enforce concurrency group and artifact verification invariants across macOS workflows` |
| **44.3** | [cap44_macos_notary_and_runner_parity.feature](../../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | `Terminate Windows E2E subprocess tree via taskkill during teardown` |

## Automated Verification & Static Gates

- **Docs-only Stage C scope:** Zero `src/`, `pyproject.toml`, or `.github/workflows/` edits in this PR.
- **Stage D toolchain:** Managed exclusively via [uv](https://docs.astral.sh/uv/); static checks run [ty](https://docs.astral.sh/ty/) (`uv run ty check`) and [Ruff](https://docs.astral.sh/ruff/) (`uv run ruff check . && uv run ruff format --check .`).
- **Determinism:** All new/modified Stage D step definitions must pass `uv run pytest -p randomly --count=5 <touched_tests>` with zero standalone `def test_*` functions.
- **Docs integrity:** Run `uv run python scripts/verify_docs_integrity.py` before opening the Stage C Docs-Only Review PR.
