@planned @cap40 @feature_40_5 @e2e
Feature: All-View GUI Hardening, Dark Mode Contrast, Resets, and Live E2E Parity
  As a NotebookBridge user across desktop (1280x720) and compact (960x640) windows
  I want all five views hardened with WCAG AA Light/Dark contrast, state resets, and real Playwright E2E coverage
  So that every workflow stays readable, focus-safe, deterministic, and persisted on disk

  Scenario: Enforce cross-notebook destructive checkbox resets and case-insensitive Merge/Create guards
    Given the user enables confirm-replace and force-prune in Compact or overwrite confirm in Merge
    When the user switches the target notebook or destination
    Then all destructive checkboxes reset to False, stale previews clear, and ProgressBar resets to 0.0 hidden
    And Merge destination collision checks and Create New suggestions compare case-insensitively
    And Merge and Compact cloud backups share timestamped=True and a single default directory
    And run_merge guards duplicate runs and disables Cancel during active remote mutation

  Scenario: Migrate hardcoded light-mode colors to SemanticPalette and re-sync banners on theme toggle
    When the user switches between Light and Dark Material 3 themes
    Then all banners, warnings, badges, and Technical Details containers use get_semantic_palette(is_dark)
    And apply_theme_mode() immediately re-syncs _sync_reauth_banner and _sync_error_banner
    And Technical Details stays hidden when no technical payload exists
    And no stale [OK]/[WARN], ContentLossGuardrail, Preflight Health Check, zero-PII, duplicate "+ ", or setup_completed=False copy remains

  Scenario: Harden Add & Sync Wizard, Source Library, Settings, and Diagnostics interactions
    When the user interacts with Step 1–3, Source Library, Settings, and Diagnostics
    Then web crawl, media extract, discover, bundle build, and health check enforce single-flight guards
    And filter TextFields preserve keyboard focus while candidate checkboxes wrap with expand=True ellipsis and Tooltips
    And Source Library uses bounded ListView/pagination, on_select filter parity, ISO date validation, YAML strip via service, batch removal summary, and ledger error warnings
    And whisper_model_dropdown auto-persists and resets properly alongside theme_mode
    And activity_log_list caps at 500 entries, clipboard feedback reflects clipboard_ok, and modal Escape dismissal works cleanly
    And resizing across 600px swaps NavigationRail and NavigationBar while preserving active view state
    And IMAP folder/host/user/password/primary_email and numeric bounds validate inline, empty imports/transcripts warn, and partial export failures never report green success
    And apply_metadata_auto_fixes invalidates compaction, empty bookmark build is a no-op, and Compact/Merge refresh/resolve/unextractable errors surface visibly
    And dashboard start/stop error paths call update_page() and _pull_and_stage avoids double pulls
    And ImportExportView displays plain-English switch messages

  Scenario: Pass stale E2E import fix, strict snapshots, Vision Goldfish rubric, and Tier 1 persistence assertions
    Given tests/e2e/gui/test_gui_full_matrix_e2e.py removes its stale StateDiagnosticsWorkspace import
    When live Playwright E2E tests and scripts/capture_gui_snapshots.py --strict execute at 1280x720 and 960x640 in Light and Dark modes
    Then all Tier 1 mutating actions persist cleanly to config.json, sync_ledger.json, or disk
    And zero console errors, page errors, server stderr tracebacks, or P0/P1 Vision Goldfish findings occur
    And ci_macos_nightly.yml smoke verification targets the --onedir binary path (Issue #17 / PR #20)
