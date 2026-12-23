Feature: 26.2a Packaging, CI Workflow, Documentation, CLI Init, and Version Synchronization

  Scenario: GitHub Actions CI workflow defines required test job and uv quality steps
    Given the GitHub Actions CI workflow file at ".github/workflows/ci.yml"
    When parsing the CI workflow YAML definition
    Then the test job should use checkout and setup-uv and execute pytest, ty check, and ruff check

  Scenario: Dockerfile defines uv toolchain stage and NotebookBridge entrypoint
    Given the container manifest at "Dockerfile"
    When reading the Dockerfile instructions
    Then it should configure the uv toolchain and define a valid ENTRYPOINT

  Scenario: RPM specfile and package build script exist with required metadata
    Given "packaging/notebookbridge-rpm.spec" and "scripts/build_packages.sh"
    When inspecting the RPM specfile and package build script contents
    Then the specfile should include notebookbridge, Version, and License and the script should invoke build steps

  Scenario: Published package verifier returns structured metadata in mock mode
    Given the published package verifier script for repository "markmaxey/notebookbridge"
    When executing verify_published_assets in mock mode for tag "v3.0.0"
    Then it should return status "ok" for tag "v3.0.0" with non-empty assets and ghcr_container info

  Scenario: Package version is synchronized to 3.12.1
    Given the installed notebookbridge package module
    When inspecting notebookbridge.__version__
    Then it should match the synchronized version "3.12.1"

  Scenario: Package main entrypoint prints CLI usage help and exits cleanly
    Given the notebookbridge package main entrypoint
    When invoking main with "--help"
    Then it should exit with code 0 and print CLI usage help output

  Scenario: README reflects NotebookBridge rebranding, badges, and live version
    Given the repository documentation at "README.md"
    When inspecting the README title, repository slug, target tools, and version reference
    Then it should reflect NotebookBridge, markmaxey/notebookbridge, AnythingLLM, and notebookbridge.__version__ without notebooklm-ingest

  Scenario: README contains Quick Start installation matrix for APT, YUM/DNF, pip wheel, and container
    Given the repository documentation at "README.md"
    When checking Quick Start installation sections in README.md
    Then it should document apt, yum or dnf, pip install, and docker or podman

  Scenario: ACCEPTANCE_TESTING documentation contains Quick Start package matrix
    Given the repository documentation at "docs/ACCEPTANCE_TESTING.md"
    When checking Quick Start installation sections in ACCEPTANCE_TESTING.md
    Then it should document apt, yum or dnf, pip, and docker or podman

  Scenario: ACCEPTANCE_TESTING documentation describes published package verification probe
    Given the repository documentation at "docs/ACCEPTANCE_TESTING.md"
    When inspecting published package probe instructions in ACCEPTANCE_TESTING.md
    Then it should reference test_published_packages_probe.py, verify_published_packages.py, and NOTEBOOKLM_CHECK_PUBLISHED=true

  Scenario: README references published package verification probe
    Given the repository documentation at "README.md"
    When checking published package probe references in README.md
    Then it should reference verify_published_packages.py or test_published_packages_probe.py
