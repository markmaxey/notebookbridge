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
