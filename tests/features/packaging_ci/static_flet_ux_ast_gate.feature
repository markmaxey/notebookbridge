Feature: Static Flet 1.1.4 UX AST Gate
  As a NotebookBridge maintainer
  I want the static UX/Flet AST gate to catch layout, spinner, threading, FilePicker, sync I/O, and HelpLinker regressions across all GUI modules
  So that Cap 38/39 and TD-041 regressions fail fast before runtime or Playwright E2E

  Scenario: Flag Flet layout, progress, threading, FilePicker, sync I/O, and HelpLinker regressions
    Given a synthetic GUI repository containing every Flet 1.1.4 static anti-pattern
    When the static UX AST gate audits the synthetic repository
    Then every anti-pattern rule reports an explicit violation with file and line number

  Scenario: Pass a compliant Flet 1.1.4 GUI module set under the latency budget
    Given a synthetic GUI repository following all Flet 1.1.4 static guardrails
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds

  Scenario: Flag direct synchronous worker, scan, and discover calls inside _on_* handlers
    Given a synthetic GUI repository with direct sync worker, scan, and discover calls in _on_* handlers
    When the static UX AST gate audits the synthetic repository
    Then every direct sync worker, scan, and discover call in _on_* handlers is flagged

  Scenario: Allow worker, scan, and discover calls dispatched off the UI thread
    Given a synthetic GUI repository dispatching worker, scan, and discover calls via background helpers
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds

  Scenario: Flag transitive UI-thread blocking calls in handlers
    Given a synthetic GUI repository where _on_* handlers transitively reach blocking calls
    When the static UX AST gate audits the synthetic repository
    Then every transitive blocking call chain from _on_* handlers is flagged

  Scenario: Allow transitive blocking calls crossed via run_background_task
    Given a synthetic GUI repository dispatching blocking calls via run_background_task
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds

  Scenario: Flag write-only Dropdown, Checkbox, and Switch backing attributes
    Given a synthetic GUI repository with write-only Dropdown, Checkbox, and Switch backing attributes
    When the static UX AST gate audits the synthetic repository
    Then every write-only control backing attribute is flagged

  Scenario: Allow Dropdown, Checkbox, and Switch backing attributes read outside UI setup
    Given a synthetic GUI repository where control backing attributes are read in behavior methods
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds

  Scenario: Flag nested ListView inside scrollable Column without right-side clearance
    Given a synthetic GUI repository with a scrollable ListView inside a scrollable Column lacking right margin
    When the static UX AST gate audits the synthetic repository
    Then the nested ListView clearance violation is flagged

  Scenario: Allow nested ListView inside scrollable Column with explicit right-side clearance
    Given a synthetic GUI repository with a scrollable ListView inside a scrollable Column having right padding
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds

  Scenario: Flag bare page.keyboard.type outside tests/e2e/gui/flet_helpers.py
    Given a synthetic E2E repository calling page.keyboard.type outside flet_helpers.py
    When the static UX AST gate audits the synthetic repository
    Then the bare page.keyboard.type violation is flagged

  Scenario: Allow page.keyboard.type inside tests/e2e/gui/flet_helpers.py
    Given a synthetic E2E repository calling page.keyboard.type only inside flet_helpers.py
    When the static UX AST gate audits the synthetic repository
    Then zero violations are reported in under 2 seconds
