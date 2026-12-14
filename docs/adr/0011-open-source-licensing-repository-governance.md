# ADR 11: Open-Source Licensing, Repository Governance, and CI/CD Automation

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Decision Outcome](#decision-outcome)
- [Status](#status)

## Context and Problem Statement
To publish the software to GitHub (`https://github.com/markmaxey/notebooklm-ingest`) as an open-source tool, the repository requires a clear permissive license, community health files ([README.md](../../README.md), [CONTRIBUTING.md](../../CONTRIBUTING.md), issue templates), and automated multi-platform CI/CD release building via [GitHub Actions](https://github.com/features/actions).

## Decision Drivers
- **Community Adoption & Legal Protection**: MIT License provides standard permissive rights with full liability disclaimer.
- **DevX & Contribution Standards**: Clear setup, quick start, and issue templates.
- **Automated Cross-Platform Releases**: GitHub Actions builds Windows `.exe`, macOS, and Linux executables on tag push.

## Decision Outcome
Chosen Options:
1. **MIT License (`LICENSE`)**:
   - Industry-standard permissive license protecting author from liability while enabling open community reuse.
2. **Community Governance Artifacts**:
   - [README.md](../../README.md): Badges, feature summary, quick start, architecture links.
   - [CONTRIBUTING.md](../../CONTRIBUTING.md): Contribution guide and development setup.
   - `.github/ISSUE_TEMPLATE/`: Structured forms for bug reports and feature requests.
3. **Multi-OS GitHub Actions CI/CD Pipeline ([.github/workflows/ci.yml](../../.github/workflows/ci.yml) and [.github/workflows/release.yml](../../.github/workflows/release.yml))**:
   - Matrix build across `windows-latest`, `macos-latest`, and `ubuntu-latest`.
   - Runs `pytest` unit tests, packages [PyInstaller](https://pyinstaller.org) executables, and attaches binary releases to GitHub Releases when tags (e.g. `v1.0.0`) are pushed.

## Status
Accepted.
