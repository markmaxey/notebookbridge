Feature: 31.3 User-First README, GUI and CLI Quick Starts and LLOC Telemetry

  Scenario: Measuring Python LLOC separately for source, tests, and scripts ignoring whitespace and docstrings
    Given sample Python modules containing blank lines, comments, multi-line continuations, and docstrings
    When scripts/measure_lloc.py computes logical lines of code
    Then it reports separate LLOC totals for src, tests, and scripts excluding comments, whitespace, and docstrings

  Scenario: Verifying user-first README, GUI Quick Start, CLI Quick Start, and LLOC metrics integrity
    Given the updated README.md, QUICKSTART_GUI.md, QUICKSTART_CLI.md, and 6_Development_View.md
    When verify_docs_integrity.py and measure_lloc.py --check-docs run
    Then all TOCs, relative links, third-party homepage links, and LLOC metric tables validate cleanly
