@planned @cap40 @feature_40_4 @core_domain
Feature: Flet 1.1.4 API Compliance, Headless Services, and Static AST Gate Zero
  As a NotebookBridge maintainer and desktop user
  I want all Flet 1.1.4 APIs, services, modal stacks, and static UX AST checks fully compliant
  So that no runtime TypeError, worker-thread UI crash, or config corruption can break the app

  Scenario: Clear all static UX AST violations across src/notebookbridge/gui/
    When scripts/audit_ux_patterns.py runs against the repository
    Then zero violations are reported across all rules
    And add_sync_wizard.py no longer instantiates a competing ft.FilePicker()
    And all 9 synchronous filesystem calls in gui/views/ are delegated to headless services

  Scenario: Use Flet 1.1.4 compliant Semantics, Container padding, Dialog sizing, Clipboard, UrlLauncher, and SnackBar APIs
    When GUI views construct interactive controls, bug-report actions, and Undo snackbars
    Then non-supporting controls are wrapped via with_semantics using ft.Semantics
    And bottom scroll padding lives on an enclosing ft.Container rather than ft.Column
    And Source Preview sizes content via ft.Container(width=880) rather than ft.AlertDialog(max_width=...)
    And Clipboard registers via page.services.append(ft.Clipboard()) and URLs open via ft.UrlLauncher().launch_url()
    And Undo clear staged sources opens via page.show_dialog(ft.SnackBar(...)) without self-wiping restored bundles

  Scenario: Harden cold-start config loading, ordered modal stack, status clamping, Help HTML escaping, and update batching
    Given a corrupted config.json or malformed schema_version
    When main(), SettingsToolsView, or reset_non_destructive() loads configuration
    Then loading falls back cleanly to AppConfig() with a warning banner and coerces schema_version safely
    And opening stacked dialogs tracks order in a list rather than a set so closing a non-top dialog preserves the top dialog
    And set_status_bar normalizes values above 1.0, clamps to [0.0, 1.0], and hides the bar at idle 0.0
    And HelpLinker escapes free-form HTML anchor values with html.escape(anchor, quote=True)
    And _update_ui() emits at most one page.update() per transition

  Scenario: Enforce worker-thread UI isolation, atomic cloud backup, safe gh reporting, and reveal path guards
    When background scans, network pulls, or diagnostic bundle builds run
    Then zero control.update() or page.update() calls execute from worker threads
    And cloud backup writes atomically with deterministic collision suffixing on matching slugs or empty IDs
    And GitHub issue reporting resolves gh via shutil.which("gh") with timeout=30.0 and redacts local paths/tokens from stderr
    And revealing a missing folder checks exists() first and shows plain-English copy
