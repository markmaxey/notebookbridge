@planned
Feature: 44.3 macOS Notarization and Runner Parity Invariants

  Scenario: Promote macos-15-intel as primary runner and isolate arm64 macos-latest best-effort job
    Given the workflow files ".github/workflows/ci_macos_nightly.yml" and ".github/workflows/release.yml"
    When inspecting their macOS runner matrix and job gating
    Then "macos-15-intel" is configured as the primary macOS runner for nightly and release builds
    And "macos-latest" arm64 is isolated as an optional or scheduled best-effort job
    And an arm64 runner-acquisition cancellation cannot mark the overall "release.yml" workflow conclusion as failure

  Scenario: Skip macOS notarytool submission gracefully when Apple credentials are absent
    Given the release workflow ".github/workflows/release.yml" runs without APPLE_DEVELOPER_ID or notarytool credentials
    When the macOS signing and notarization steps execute
    Then the workflow logs an explicit skip notice for both codesign and "xcrun notarytool submit"
    And the job proceeds to archive packaging without failing on unsigned forks or PRs

  Scenario: Run notarytool submit and stapler staple strictly when release credentials exist
    Given the release workflow ".github/workflows/release.yml" runs with APPLE_DEVELOPER_ID and notarytool secrets configured
    When the macOS release packaging step completes
    Then it executes "xcrun notarytool submit --wait" against the signed macOS artifact
    And it executes "xcrun stapler staple" and verifies the stapled ticket strictly without swallowing errors

  Scenario: Enforce concurrency group and artifact verification invariants across macOS workflows
    Given the workflow files ".github/workflows/ci_macos_nightly.yml" and ".github/workflows/release.yml"
    When validating workflow YAML parity invariants
    Then "ci_macos_nightly.yml" defines a concurrency group with cancel-in-progress enabled
    And release artifact uploads preserve expected Linux, Windows, and macOS asset naming conventions
    And both workflows maintain fail-fast false and startup smoke-probe verification steps

  Scenario: Terminate Windows E2E subprocess tree via taskkill during teardown
    Given a Windows Playwright E2E session launches a wrapped "uv" subprocess via "_terminate_subprocess" in "tests/e2e/gui/conftest.py"
    When teardown runs on Windows where "os.killpg" is unavailable
    Then it invokes "taskkill /T /F /PID <pid>" to terminate the process tree
    And no orphaned "notebookbridge.exe" or "msedge.exe" child processes remain after teardown
