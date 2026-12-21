@planned @cap41 @feature_41_5 @packaging_ci
Feature: CI Failure Evidence Bundles, Strict Visual Snapshots, and cp1252 Encoding Gate
  As a NotebookBridge release engineer
  I want rich CI failure artifacts, path-filtered visual snapshots, and cp1252 encoding checks
  So that GUI regressions are diagnosed quickly without rerunning locally and never break Windows consoles

  Scenario: Upload Playwright evidence bundles on @pytest.mark.gui_e2e failure in CI
    Given a GitHub Actions workflow run where a @pytest.mark.gui_e2e test fails
    When the failure upload step executes in .github/workflows/ci.yml
    Then the artifact bundle contains Playwright trace.zip, failure screenshot, browser console log, and server stderr

  Scenario: Run path-filtered strict GUI snapshot verification on GUI changes
    Given a pull request modifying files under src/notebookbridge/gui/ or tests/e2e/gui/
    When GitHub Actions evaluates the snapshot job
    Then scripts/capture_gui_snapshots.py --strict runs and gates the PR on clean renders

  Scenario: Enforce PYTHONIOENCODING=cp1252 on coverage gate and CLI smoke journeys
    Given scripts/validate_all.sh Step 1.5 and CI smoke steps
    When verify_journey_coverage.py and CLI smoke journeys execute with PYTHONIOENCODING=cp1252
    Then all stdout and stderr complete without UnicodeEncodeError
