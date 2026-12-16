Feature: 32.1 Standalone flet-desktop Window Launch and GUI Audio Studio Removal
  As a NotebookBridge desktop user
  I want notebookbridge-gui to launch in a standalone native desktop window without Audio Studio clutter
  So that NotebookBridge feels like a focused desktop app outside any browser

  Scenario: Launch standalone native desktop window when display is available and flet-desktop is installed
    Given flet-desktop is installed and a desktop display environment is active
    When the user invokes "notebookbridge gui" or "notebookbridge-gui" without "--web"
    Then the launcher starts Flet in native desktop window mode using ft.AppView.FLET_APP without opening a web browser

  Scenario: Bundle flet_desktop assets in PyInstaller and verify native window startup smoke on Windows and X11 Linux
    Given pyproject.toml, packaging/notebookbridge.spec, and the CI package-smoke workflow
    When PyInstaller builds the standalone executable and CI runs platform startup probes
    Then flet_desktop assets and binaries are bundled cleanly, Windows and xvfb-run Linux native startup smoke checks pass, and macOS bundle smoke passes

  Scenario: Sanitize notebooks/<slug>/ paths across Windows and POSIX
    Given notebook names containing spaces, colons, slashes, trailing dots, or Windows reserved names such as CON or NUL
    When sanitize_notebook_slug resolves per-notebook directory paths under notebooks/<notebook_slug>/
    Then every generated path is valid, non-traversing, and consistent across Windows NTFS and POSIX filesystems

  Scenario: Fall back to web mode only on headless environments or explicit --web flag
    Given a headless Linux or WSL environment without a display or an explicit "--web" CLI flag
    When the user invokes "notebookbridge gui"
    Then the launcher falls back cleanly to Flet web mode and logs the fallback reason

  Scenario: Remove Audio Studio from GUI navigation while keeping media ingestion in Import, Process and Export
    Given the desktop GUI navigation shell is initialized
    When inspecting all sidebar destinations, menus, and PyInstaller hidden imports
    Then Audio Studio is absent from the GUI while YouTube and podcast media ingestion remains available in Import, Process and Export
