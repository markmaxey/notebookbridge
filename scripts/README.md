# Repository Automation & Verification Scripts

Automation utilities executed locally via `uv run` and inside [GitHub Actions](https://github.com/features/actions) workflows.

```mermaid
flowchart LR
    Val["validate_all.sh"] --> Sync["sync_version.py"]
    Val --> Docs["verify_docs_integrity.py"]
    Val --> Rel["verify_published_packages.py"]
    Val --> LLOC["measure_lloc.py"]
    Build["build_packages.sh"] --> Pkg["packaging/README.md"]
```

## Files

| Script | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker enabling typed imports in verification tests |
| [build_packages.sh](build_packages.sh) | Builds `.whl`, `.deb`, `.rpm`, and binary release artifacts |
| [check_case_collisions.py](check_case_collisions.py) | Fails if git-tracked paths collide on case-insensitive filesystems (macOS APFS / Windows NTFS) |
| [ci_probe_verify.py](ci_probe_verify.py) | Executes automated DOM selector drift checks for nightly canary workflows |
| [measure_lloc.py](measure_lloc.py) | Calculates Python logical lines of code (LLOC) telemetry and syncs docs |
| [setup_test_config.py](setup_test_config.py) | Generates zero-PII `.env.test` templates and verifies `.gitignore` exclusions |
| [sync_version.py](sync_version.py) | Audits SemVer 2.0.0 synchronization, changelog completeness, and active doc links |
| [validate_all.sh](validate_all.sh) | Master local pre-commit validation gate (`uv`, `ruff`, `ty`, `pytest`, security, docs) |
| [verify_docs_integrity.py](verify_docs_integrity.py) | Offline verifier for folder `README.md`s, TOCs, 3rd-party links, Gherkin layout, traceability, and [Mermaid](https://mermaid.js.org) syntax |
| [verify_published_packages.py](verify_published_packages.py) | Verifies published release packages (`.deb`, `.rpm`, `.whl`, [SPDX](https://spdx.dev) SBOM, OCI) |
