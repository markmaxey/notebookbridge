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

  Scenario: Harvest _internal directory tree into WiX MSI components
    Given a DesktopInstallerGenerator and a temp onedir bundle with nested "_internal" files
    When generating the WiX .wxs manifest with dist_dir for both "perUser" and "perMachine" scopes
    Then every nested "_internal" file is emitted as a unique WiX File component with valid IDs
    And "perUser" components use HKCU RegistryValue KeyPath and RemoveFolder per subdirectory
    And "perMachine" components use File KeyPath="yes" without HKCU registry keys
    And repeated generation produces byte-identical WiX XML

  Scenario: Release workflow passes dist_dir and smoke-tests installed MSI executable
    Given the release workflow ".github/workflows/release.yml" runs on "windows-latest"
    When inspecting the MSI generation and lifecycle verification steps
    Then the WiX generation step passes dist_dir pointing to "dist/notebookbridge"
    And the MSI lifecycle step verifies "notebookbridge.exe" and "_internal" files exist after install
    And the MSI lifecycle step executes the installed binary with "--help" and checks exit code before uninstall

  Scenario: Dual-binary PyInstaller spec ships windowless GUI launcher alongside CLI
    Given the PyInstaller spec "packaging/notebookbridge.spec" and GUI entrypoint
    When inspecting the executable and COLLECT definitions
    Then the spec defines "notebookbridge" with console=True and "notebookbridge-gui" with console=False in the same COLLECT
    And the default WiX MSI manifest targets "notebookbridge-gui.exe" for shortcuts while installing "notebookbridge.exe"
    And the Windows signing and MSI lifecycle steps cover both "notebookbridge.exe" and "notebookbridge-gui.exe"

  Scenario: Release workflow smoke-checks zip, tar.gz, deb, and dmg artifacts across OSes
    Given the release workflow ".github/workflows/release.yml"
    When inspecting artifact smoke-check steps across Windows, Linux, and macOS jobs
    Then Windows verifies the extracted ".zip" payload and runs bounded "--help" with cleanup
    And Linux verifies both the extracted ".tar.gz" and "dpkg-deb -x" ".deb" payloads with timeout "--help"
    And both macOS Intel and arm64 jobs verify ".tar.gz" and mounted ".dmg" payloads with trap "hdiutil detach"
