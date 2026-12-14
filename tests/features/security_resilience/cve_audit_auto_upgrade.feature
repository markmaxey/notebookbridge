Feature: 22.1 Automated Dependency CVE Audit & Auto-Upgrade Build Step

  Scenario: Automated CVE audit identifies vulnerable dependency and bumps package lock
    Given a dependency manifest with a mock CVE vulnerability
    When the build script executes automated CVE audit and remediation
    Then the vulnerable dependency lock entry is upgraded via uv lock
    And all quality gates pass successfully

  Scenario: Halting build when dependency CVE upgrade causes quality gate failure
    Given a dependency whose auto-upgrade causes breaking API or test failure
    When the automated CVE remediation tool attempts to upgrade the dependency
    Then the build engine catches the quality gate failure
    And the build halts with a diagnostic remediation report
