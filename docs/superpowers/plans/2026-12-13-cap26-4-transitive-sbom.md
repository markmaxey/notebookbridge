# Feature 26.4: Transitive Python Dependency SPDX 2.3 SBOM Generator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite `SPDXSBOMGenerator` in `src/notebookbridge/packaging/sbom.py` to resolve the full transitive Python dependency closure from `uv.lock`, `pyproject.toml`, and `importlib.metadata`, emitting real versions, SHA-256 checksums, PURLs, SPDX licenses, and `DEPENDS_ON` / `TEST_DEPENDENCY_OF` relationships while strictly excluding external SaaS web interfaces.

**Architecture:** Parse `uv.lock` and `pyproject.toml` with stdlib `tomllib`, index `[[package]]` entries by `(norm_name, version)` (plus `by_name` lookup for multi-version platform splits like `soupsieve`), walk transitive runtime and `dev`/`test`/`lint`/`audit` closures separately, enrich installed license metadata safely via `importlib.metadata`, sanitize SPDX IDs, and preserve backward-compatible `SPDXSBOMGenerator(...)` and `export_sbom_json(...)` signatures.

**Tech Stack:** Python 3.11+ (`tomllib`, `importlib.metadata`, `hashlib`, `re`, `pathlib`), `uv.lock`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)

## Global Constraints

- Zero new external binaries or dependencies (use Python stdlib `tomllib` and `importlib.metadata`).
- 100% Gherkin BDD: all tests live in `tests/features/84_transitive_sbom_generator.feature` and `tests/step_defs/test_84_transitive_sbom_generator.py`.
- Preserve 100% backward compatibility with [tests/step_defs/test_layer11_7_package_matrix_sbom.py](../../../tests/step_defs/test_layer11_7_package_matrix_sbom.py), including explicit `version` overrides passed to `generate_spdx_sbom(project_name=..., version=...)`.
- Every `SPDXID` must match `^[A-Za-z0-9.-]+$` and remain globally unique even when a package appears with multiple versions in `uv.lock`.

## Review Focus

- Platform-split packages appearing multiple times in `uv.lock` (e.g., `soupsieve` with different versions) must not collide on `SPDXID` -> pinned in Task 1.
- Non-Linux platform-specific packages in `uv.lock` (e.g., `colorama`, `macholib`, `pefile`, `pywin32-ctypes`, `httpx2-jsfetch`) raising `importlib.metadata.PackageNotFoundError` on Linux must resolve cleanly to `"NOASSERTION"` without crashing -> pinned in Task 1.
- Packages with verbose multi-line `License` headers (not valid SPDX identifiers) must fall back to `"NOASSERTION"` while `License-Expression` or OSI `Classifier` entries map to canonical SPDX IDs (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `MPL-2.0`, `ISC`) -> pinned in Task 1.
- `uv.lock` root `[package.dev-dependencies]` dict tables (`dev`, `lint`, `test`, `audit`) must produce `TEST_DEPENDENCY_OF` relationships targeting `SPDXRef-Package-<project_name>` -> pinned in Task 1.
- External SaaS URLs/hosts (`notebooklm.google.com`, `AnythingLLM`, `LocalRAG`, IMAP hosts) must never appear in SBOM `packages`, `downloadLocation`, or `externalRefs` -> pinned in Task 2.

---

### Task 1: Story 26.4.1 — `uv.lock` Transitive Closure, PURLs, Checksums, SPDX IDs & Licenses

**Files:**
- Modify: [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py)
- Create: `tests/features/84_transitive_sbom_generator.feature` (Scenarios 1 & 2)
- Create: `tests/step_defs/test_84_transitive_sbom_generator.py` (Scenarios 1 & 2 bindings)

**Interfaces:**
- Consumes: `uv.lock`, `pyproject.toml`, `importlib.metadata.metadata`, `notebookbridge.__version__`.
- Produces:
  - `SPDXSBOMGenerator(project_name: str = "notebookbridge", version: str = __version__, project_root: Path | str | None = None)`
  - `SPDXSBOMGenerator.generate_spdx_sbom(self, project_name: str = "notebookbridge", version: str = __version__) -> dict[str, Any]`

- [ ] **Step 1: Write failing Scenarios 1 & 2 in `tests/features/84_transitive_sbom_generator.feature` and `tests/step_defs/test_84_transitive_sbom_generator.py`**

Verify:
  - Generated SPDX 2.3 SBOM includes >30 packages covering runtime (`flet`, `playwright`, `cryptography`, `fastapi`, `uvicorn`, `trafilatura`, `pillow`) and transitive/test dependencies (`pytest`, `pytest-bdd`, `starlette`, `pydantic`).
  - Contains `DESCRIBES`, `DEPENDS_ON`, and `TEST_DEPENDENCY_OF` relationships with unique valid `SPDXID`s (`^[A-Za-z0-9.-]+$`).
  - Every dependency package entry includes its real `uv.lock` version, 64-hex-char `SHA256` checksum, `pkg:pypi/<norm>@<ver>` PURL `externalRef`, and SPDX license identifier (or `"NOASSERTION"`).
  - Non-installed platform packages (`PackageNotFoundError`) and verbose non-SPDX license headers resolve cleanly to `"NOASSERTION"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_84_transitive_sbom_generator.py -v`
Expected: FAIL (current `sbom.py` returns hardcoded 3 packages `notebookbridge`, `pytest 8.0.0`, `pydantic 2.6.0` with no PURLs or `TEST_DEPENDENCY_OF`).

- [ ] **Step 3: Implement transitive `uv.lock` + `pyproject.toml` + `importlib.metadata` resolver in `src/notebookbridge/packaging/sbom.py`**

Implement:
  1. `_normalize_pkg_name(name)` (`re.sub(r"[-_.]+", "-", name).lower()`) and `_sanitize_spdx_id(raw)` (`re.sub(r"[^A-Za-z0-9.-]+", "-", raw)`).
  2. `_parse_lockfile(lock_path)` indexing every `[[package]]` by `(norm_name, version)` and `by_name[norm_name]`, parsing both `dependencies` lists and `dev-dependencies` dicts, and extracting SHA-256 digests from `wheels[0].hash` or `sdist.hash`.
  3. Transitive BFS walks starting from runtime roots (`[project].dependencies`) -> `DEPENDS_ON` and dev/test roots (`[dependency-groups]` `dev`, `test`, `lint`, `audit`) -> `TEST_DEPENDENCY_OF` targeting `root_spdx_id`, plus inter-package `DEPENDS_ON` edges.
  4. `_resolve_spdx_license(name)` catching `PackageNotFoundError`, checking `License-Expression`, mapping OSI `Classifier` entries (`MIT License` -> `MIT`, `Apache Software License` -> `Apache-2.0`, `BSD License` -> `BSD-3-Clause`, `Mozilla Public License 2.0` -> `MPL-2.0`, `ISC License` -> `ISC`), and falling back to `"NOASSERTION"`.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_84_transitive_sbom_generator.py tests/step_defs/test_layer11_7_package_matrix_sbom.py -v && uv run ty check && uv run ruff check src/notebookbridge/packaging/sbom.py tests/step_defs/test_84_transitive_sbom_generator.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/packaging/sbom.py tests/features/84_transitive_sbom_generator.feature tests/step_defs/test_84_transitive_sbom_generator.py
git commit -m "feat(cap26.4): resolve full transitive Python dependency closure from uv.lock in SPDXSBOMGenerator"
```

---

### Task 2: Story 26.4.2 — SaaS Endpoint Exclusion, Tool Creator String & Export Verification

**Files:**
- Modify: [src/notebookbridge/packaging/sbom.py](../../../src/notebookbridge/packaging/sbom.py) (`_EXCLUDED_SAAS_IDENTIFIERS`, creator string `"Tool: NotebookBridge SPDXSBOMGenerator-<version>"`, `export_sbom_json`)
- Modify: `tests/features/84_transitive_sbom_generator.feature` (Scenario 3)
- Modify: `tests/step_defs/test_84_transitive_sbom_generator.py` (Scenario 3 bindings)

**Interfaces:**
- Consumes: `SPDXSBOMGenerator.generate_spdx_sbom`.
- Produces: SaaS-free SPDX 2.3 JSON export with `"Tool: NotebookBridge SPDXSBOMGenerator-<version>"`.

- [ ] **Step 1: Append Scenario 3 to `tests/features/84_transitive_sbom_generator.feature` and bindings in `tests/step_defs/test_84_transitive_sbom_generator.py`**

Verify:
  - Zero SaaS endpoints (`notebooklm.google.com`, `google-notebooklm`, `anythingllm`, `localrag`, `imap.gmail.com`) appear in `packages`, `downloadLocation`, or `externalRefs`.
  - `creationInfo.creators` contains `f"Tool: NotebookBridge SPDXSBOMGenerator-{version}"`.
  - Explicit `generate_spdx_sbom(project_name="custom-app", version="9.9.9")` honors `"custom-app"` and `"9.9.9"`, and `export_sbom_json` writes valid 2-space-indented JSON.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_84_transitive_sbom_generator.py -k "SaaS" -v`
Expected: FAIL (`Tool: NotebookLM SPDXSBOMGenerator-...` still present or SaaS guard not yet asserted).

- [ ] **Step 3: Enforce SaaS exclusion filter and `"Tool: NotebookBridge SPDXSBOMGenerator-<version>"` in `src/notebookbridge/packaging/sbom.py`**

Add explicit `_SAAS_EXCLUSION_PATTERNS` filter guarding package emission and update `creators` entry to `f"Tool: NotebookBridge SPDXSBOMGenerator-{p_version}"`.

- [ ] **Step 4: Run full SBOM test suite and quality checks**

Run: `uv run pytest tests/step_defs/test_84_transitive_sbom_generator.py tests/step_defs/test_layer11_7_package_matrix_sbom.py -v && uv run ty check && uv run ruff check src/notebookbridge/packaging/sbom.py tests/step_defs/test_84_transitive_sbom_generator.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/packaging/sbom.py tests/features/84_transitive_sbom_generator.feature tests/step_defs/test_84_transitive_sbom_generator.py
git commit -m "feat(cap26.4): enforce SaaS exclusion and NotebookBridge creator metadata in SPDX 2.3 SBOM"
```
