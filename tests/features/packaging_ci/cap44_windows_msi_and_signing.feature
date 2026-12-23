@planned
Feature: 44.1 Compiled Windows MSI Installer and Authenticode Signing Gate

  Scenario: Generate per-user WiX .wxs manifest with MajorUpgrade and shortcuts
    Given a DesktopInstallerGenerator configured for a per-user Windows release
    When generating the WiX .wxs manifest for version "4.0.0"
    Then the manifest declares InstallScope "perUser" targeting LocalAppDataFolder without admin UAC elevation
    And the manifest contains a MajorUpgrade element that rejects downgrades and uses UpgradeCode
    And the manifest includes a Start Menu shortcut and an optional Desktop shortcut for "notebookbridge-gui.exe"

  Scenario: Enforce signtool verify /pa gate when signing secrets are configured
    Given the release workflow ".github/workflows/release.yml" runs on "windows-latest" with signing secrets configured
    When packaging signs the frozen executable and compiled ".msi" installer
    Then the workflow executes "signtool verify /pa" against both the signed ".exe" and ".msi"
    And the release job fails if Authenticode verification returns a non-zero exit code

  Scenario: Skip Authenticode signing gracefully when signing secrets are absent
    Given the release workflow ".github/workflows/release.yml" runs on "windows-latest" without signing secrets
    When the Windows signing step executes
    Then it logs an explicit skip message without failing the build
    And the unsigned ".msi" packaging step still runs on fork or unconfigured dispatch builds

  Scenario: Verify .msi install, upgrade, and uninstall lifecycle in packaging CI
    Given the packaging CI lifecycle gate runs on "windows-latest" with built ".msi" artifacts for versions "4.0.0" and "4.1.0"
    When executing silent per-user install of "4.0.0", in-place MajorUpgrade to "4.1.0", and uninstall via "msiexec"
    Then the "4.0.0" binary installs under the user profile directory without elevation
    And the "4.1.0" upgrade replaces the previous version cleanly with zero duplicate entries
    And uninstall removes the application binary and registered shortcuts cleanly
