Feature: Click-Every-Action GUI/CLI Parity, Frozen-Binary Probe & AI Visual QA Gate
  As a NotebookBridge maintainer and release gate
  I want automated behavioral Playwright E2E, fault-injection, CLI parity, static AST UX/import checks, and frozen-binary functional probes
  So that GUI regressions, broken selectors, layout overlaps, and packaging failures are caught before human testing

  Scenario: Verify click-every-CTA GUI journeys, GUI-CLI parity, frozen-binary functional probe, and desktop screenshot layout
    Given a clean cold-start environment with zero config.json and deterministic offline fault fixtures
    When the behavioral Playwright suite exercises every primary CTA, external-boundary fault, CLI parity command, static AST UX gate, and clean-room --onedir probe
    Then all cold-start and fault journeys pass with zero leaked modal overlays, valid 1280x720 Light and Dark screenshots, and CLI-GUI output parity
    And static UX/import AST gates and startup/scale timing budgets pass across CI targets
