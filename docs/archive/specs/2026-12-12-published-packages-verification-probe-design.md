# Published Packages Availability Probe Design

> **Document Status:** Approved
> **Date:** 2026-12-12
> **Author:** OpenCode Agent

## 1. Executive Summary & Intent

To verify that published release artifacts (`.deb`, `.rpm`, `.whl`, `.tar.gz`, standalone binaries) and OCI container images (`ghcr.io/markmaxey/notebookbridge`) exist and are downloadable without downloading full payload binaries, this design provides an automated HTTP HEAD and API verification probe test.

---

## 2. Technical Design & Interfaces

1. **`scripts/verify_published_packages.py`**:
   - Query GitHub Releases API (`https://api.github.com/repos/markmaxey/notebookbridge/releases/tags/v2.9.0` or `latest`).
   - Issues `HTTP HEAD` requests against release asset URLs to verify `HTTP 200` or `HTTP 302` redirects.
   - Probes GHCR container image availability (`https://ghcr.io/v2/markmaxey/notebookbridge/manifests/v2.9.0` or `latest` / HTTP HEAD).

2. **`tests/e2e/smoke/test_published_packages_probe.py`**:
   - Pytest wrapper using `@pytest.mark.live_smoke` or `@pytest.mark.published_probe` allowing opt-in execution via:
     `NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/e2e/smoke/test_published_packages_probe.py -v --no-cov`

3. **Documentation Sync**:
   - Update `docs/ACCEPTANCE_TESTING.md` and `README.md` to document the verification probe command.
