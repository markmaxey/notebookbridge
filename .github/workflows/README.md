# GitHub Actions Workflows

Automated [GitHub Actions](https://github.com/features/actions) workflows validating pull requests, running nightly selector canary checks, and publishing release binaries and packages.

```mermaid
flowchart TB
    PR["Push / PR to master"] --> CI["ci.yml: Ruff, ty, pytest, Security, PyInstaller"]
    Sched["Nightly Cron"] --> Probe["ci_nightly_probe.yml: DOM Selector Probe"]
    Tag["Release Tag vX.Y.Z"] --> Rel["release.yml: Wheel, DEB, RPM, Binaries, SBOM"]
```

## Files

| Workflow | Trigger | Purpose |
| :--- | :--- | :--- |
| [ci.yml](ci.yml) | Push (`master`, `feat/**`, `fix/**`), PR | Runs `uv` lint, `ty`, `pytest`, security gates, and [PyInstaller](https://pyinstaller.org) smoke checks on Linux/Windows |
| [ci_nightly_probe.yml](ci_nightly_probe.yml) | Scheduled / Dispatch | Executes [Google NotebookLM](https://notebooklm.google.com) selector drift canary probes |
| [release.yml](release.yml) | Tag `v*` | Builds wheels, `.deb`, `.rpm`, [Docker](https://www.docker.com) images, executables, and [SPDX](https://spdx.dev) SBOM assets |
