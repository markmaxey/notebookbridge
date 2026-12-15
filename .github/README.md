# GitHub Automation & Issue Templates

This directory holds [GitHub Actions](https://github.com/features/actions) workflows and issue templates for NotebookBridge CI/CD, security gates, nightly canary probes, and release packaging.

```mermaid
flowchart LR
    Templates["ISSUE_TEMPLATE/README.md"] --> Issues["GitHub Issues"]
    Workflows["workflows/README.md"] --> CI["CI, Nightly Probes & Releases"]
```

## Subdirectories

| Subdirectory | Purpose |
| :--- | :--- |
| [ISSUE_TEMPLATE/README.md](ISSUE_TEMPLATE/README.md) | Structured GitHub issue templates for bug reports and feature requests |
| [workflows/README.md](workflows/README.md) | Automated CI quality gates, nightly selector probe, and multi-OS release pipelines |

## Files

| File | Description |
| :--- | :--- |
| [actionlint.yaml](actionlint.yaml) | `actionlint` runner-label allowlist for `macos-15-intel` |
