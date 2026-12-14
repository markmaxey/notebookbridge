# Zero-Context Goldfish Adversarial Spec Review Report: Capability 28

**Date:** 2026-12-14
**Target:** [docs/superpowers/specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md](2026-12-14-cap28-macos-nightly-parity-determinism-spec.md)
**Governing Documents:**
- [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
- [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)
- [docs/superpowers/specs/2026-12-14-cap28-pre-mortem-audit.md](2026-12-14-cap28-pre-mortem-audit.md)
- [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)
- [.github/workflows/release.yml](../../../.github/workflows/release.yml)

---

## 1. Verdict

**Verdict:** `APPROVED`

Following the re-audit of the updated technical design spec [docs/superpowers/specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md](2026-12-14-cap28-macos-nightly-parity-determinism-spec.md) against [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), all previous review findings (**B-1**, **M-1**, **M-2**, **N-1**, and **N-2**) have been completely resolved. The spec is robust, fully compliant with repository orchestration standards, and ready for Stage D (`writing-plans` -> `subagent-driven-development`).

---

## 2. Re-Audit Findings Resolution Matrix

| Finding ID | Severity | Description | Resolution Status | Verification Evidence in Spec |
| :---: | :---: | :--- | :---: | :--- |
| **B-1** | **Blocker** | Missing executable `Given/When/Then` Gherkin blocks for Feature 28.3 | **RESOLVED** | Section 2 (`Feature 28.3`) now contains full executable Gherkin blocks with `Feature: 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps` and complete `Given`, `When`, `Then`, `And`, and `@gui_e2e` steps for all 4 scenarios matching ADR 0009 1:1. |
| **M-1** | **Major** | GitHub Actions artifact name collision in `release.yml` matrix | **RESOLVED** | Story 28.1.1 explicitly specifies that `actions/upload-artifact@v4` in `build-macos-executable` uses `name: binary-${{ matrix.os }}` across `[macos-latest, macos-15-intel]` so runner uploads never collide and downstream `publish-release`'s `pattern: binary-*` merges both assets cleanly. |
| **M-2** | **Major** | Outer scope `NotebookBridgeUniversalApp` lifecycle & cleanup in `run_universal_app` | **RESOLVED** | Story 28.2.1 explicitly details that when `web=True`, `run_universal_app()` passes `build_web_session_entrypoint(form_factor)` directly to `ft_app.run(...)` without instantiating an outer `app` singleton, and `finally:` only calls `app._shutdown_session()` if `app is not None`, leaving per-session cleanup to `page.on_disconnect = session_app._shutdown_session`. |
| **N-1** | **Nit** | Sequential E2E viewport testing vs web session pollution in Feature 28.3 | **RESOLVED** | Story 28.3.3 explicitly directs that `test_92_gui_viewport_sweep_e2e.py` must use isolated browser contexts (`browser.new_context(viewport=...)`) and non-mutating root/navigation checks so Feature 28.3 tests pass independently on its worktree prior to merging Feature 28.2. |
| **N-2** | **Nit** | `ParallelExtractor.__init__` keyword-only parameter placement | **RESOLVED** | Story 28.3.1 explicitly specifies the keyword-only signature `*, use_process_pool: bool = True, mp_start_method: str \| None = None`, validates non-None values against `multiprocessing.get_all_start_methods()` raising `ValidationError`, and passes `mp_context` to `ProcessPoolExecutor` only when `use_process_pool=True` and `mp_start_method is not None`. |

---

## 3. Comprehensive Audit Criteria Checklist

| Audit Criterion | Status | Evidence / Analysis |
| :--- | :---: | :--- |
| **1. Modern Python & Toolchain (`uv`/`ty`/`ruff`)** | **PASS** | Strict `uv` execution model; no `requirements.txt`, `setup.py`, or bare `python`/`pip`. Interfaces typed (`Callable[[ft.Page], None]`, `str \| None`). All stories require `uv run ty check src`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run pytest`. |
| **2. Capability -> Feature -> Story & Gherkin Parity** | **PASS** | Capability AC and Feature ACs align with [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md). All 8 Gherkin scenario titles match 1:1. Full `Given/When/Then` coverage is present across all features (28.1, 28.2, and 28.3). |
| **3. Pre-Mortem Hardening Coverage (PM-1 to PM-5)** | **PASS** | PM-1 to PM-5 have concrete, verified hardening actions. `ci.yml` `macos-ci` contract is preserved for `test_82` compatibility. Matrix artifact naming and web session lifecycle corner cases are addressed. |
| **4. Disjoint Wave 3 File Matrix** | **PASS** | Features 28.1, 28.2, and 28.3 have 0 overlapping production or test files in Section 3. Concurrent git worktrees can be created without file conflicts. |
| **5. Markdown Link Integrity** | **PASS** | Every relative Markdown hyperlink resolves to an existing file on disk. All planned/uncreated files are properly formatted as inline code spans rather than broken links. |

---

## 4. Final Recommendation

Capability 28 is **APPROVED** to proceed to:
1. `smart-docs` diagram synchronization in [docs/architecture/](../../architecture/).
2. Pre-execution git checkpoint commit.
3. Superpowers `writing-plans` decomposition into atomic TDD User Stories.
4. Concurrent worktree execution via `subagent-driven-development`.
