Feature: PyInstaller Packaging and GitHub Actions Release Workflow

  Scenario: PyInstaller spec file generation and entrypoint resolution
    Given a target spec output path "packaging/notebooklm.spec"
    When I generate the PyInstaller spec file
    Then the spec file content should contain "cli.py" entrypoint resolution
    And the spec file content should include hidden imports for "notebooklm" modules
    And the spec file should exist on disk at "packaging/notebooklm.spec"

  Scenario: Root PyInstaller spec file generation
    Given a target spec output path "notebooklm.spec"
    When I generate the PyInstaller spec file
    Then the spec file content should contain "cli.py" entrypoint resolution
    And the spec file content should include hidden imports for "notebooklm" modules
    And the spec file should exist on disk at "notebooklm.spec"

  Scenario: PyInstaller build options retrieval
    Given the packaging module
    When I request the PyInstaller build options
    Then the build options should contain "packaging/notebooklm.spec"
    And the build options should contain "--noconfirm"
    And the build options should contain "--clean"

  Scenario: PyInstaller binary executable compilation CLI command generation
    Given the packaging module
    When I request the compilation command for spec path "packaging/notebooklm.spec"
    Then the compilation command should start with "pyinstaller"
    And the compilation command should include "packaging/notebooklm.spec"
    And the compilation command should include "--noconfirm"
    And the compilation command should include "--clean"

  Scenario: GitHub Actions release workflow validation
    Given the GitHub Actions release workflow file ".github/workflows/release.yml"
    When I read the workflow file
    Then the workflow should trigger on tags matching "v*"
    And the workflow matrix should include "ubuntu-latest", "windows-latest", and "macos-latest"
    And the workflow should run "pyinstaller" to build executables
