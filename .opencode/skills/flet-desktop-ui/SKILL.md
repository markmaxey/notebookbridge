---
name: flet-desktop-ui
description: Use when designing, modifying, or reviewing NotebookBridge Flet 1.1.4 GUI views, controls, async background updates, scrolling layouts, progress indicators, or Playwright E2E selectors under src/notebookbridge/gui/ or tests/e2e/gui/.
---

# Flet 1.1.4 Desktop & Web UI Patterns (NotebookBridge)

Build predictable, responsive, Playwright-testable [Flet](https://flet.dev) `1.1.4` interfaces by keeping views thin, marshaling every UI mutation onto the active UI loop, preserving control identity, and setting explicit Material 3 + Flutter semantics attributes.

## Quick Reference

| Area | Required Pattern | Avoid |
| :--- | :--- | :--- |
| **`flet-mcp` Verification** | Query `flet-mcp` (`tools["flet"].get_api(name)`, enum lookups, or examples via `execute`) before adding or modifying any Flet `1.1.4` control, theme token, icon, or event signature | Guessing Flet `1.1.4` constructor kwargs, event handler signatures, theme tokens, or sync/async method behavior from memory |
| **View Boundary** | Keep `src/notebookbridge/gui/views/` as passive presentation adapters calling headless services (`SourceLibraryService`, `SyncLedgerService`, `PipelineCoordinator`). **Note:** Existing views (`add_sync_wizard.py` ~177 KB, `universal_app.py` ~87 KB, `settings_tools.py` ~73 KB, `compact_notebook.py` ~65 KB, `merge_notebooks.py` ~54 KB, `source_library.py` ~50 KB) are legacy monoliths—keep targeted bug fixes scoped and do not trigger opportunistic rewrites | Direct file I/O (`Path.iterdir`, `read_text`, `write_text`), business rules, or pipeline orchestration inside views |
| **Async & Thread Safety** | Dispatch I/O via `coordinator.run_background_task(..., page=page)` or enqueue UI callbacks through `page.run_task`; verify `getattr(control, "page", None) is not None` before `.update()` | Calling `page.update()` or `control.update()` from worker `threading.Thread`s or unmounted controls; bare `except Exception: pass` swallowing state errors |
| **Targeted Updates** | Mutate existing control properties (`.value`, `.visible`, `.disabled`, `.controls`) and update only that control or container; cache view controllers per app session | Rebuilding the entire view (`_build_active_view_content`) on state changes, which destroys active focus in inline `+ Create New...` or filter fields |
| **Scroll & Layout** | Put `scroll=ft.ScrollMode.ALWAYS` (or `AUTO` with `expand=True` on the scrolling `Column` itself inside a bounded `expand=True` host); wrap multi-chip selectors (`wrap=True`) instead of horizontal scrolling; constrain spacing to the `4 / 8 / 16 / 24 / 32` Material 3 scale | Putting `expand=True` inside `ft.Row(wrap=True)` (collapses `TextField` into a grey un-editable box), nesting `expand=True` inside a `Column(scroll=...)`, or blocking wheel scroll on `1280x720` viewports |
| **File Pickers** | Share a single centralized `FilePicker` on `NotebookBridgeUniversalApp` and invoke `get_directory_path` / `pick_files` asynchronously via `page.run_task` | Creating competing `FilePicker` instances in individual views or calling async picker methods synchronously without `run_task` |
| **Progress & Idle State** | Initialize `ft.ProgressBar(value=0)` and reset terminal/switch/error states explicitly to `progress=0.0` | Defaulting `progress=None` (triggers infinite indeterminate spinner loop on idle or `Switch Notebook`) |
| **Playwright Semantics** | Give every interactive control a unique accessible label (`label`, `tooltip`, or `semantics_label`); use `ft.FilledButton` / `ft.OutlinedButton` / `ft.TextButton`; verify real clicks, `bounding_box()` width/height, keyboard typing, and visual screenshots via `playwright-best-practices` & `webapp-testing` | Duplicate labels across `TextField` and submit `Button`, bare clickable `ft.Container(on_click=...)` without `semantics_label` / `tooltip`, `el.evaluate("el => el.click()")` bypasses, or canvas-only `scrollWidth` overflow checks |
| **Flet 1.1.4 APIs** | `ft.Border.all(...)`, `ft.Padding.symmetric(...)`, `ft.Colors.*`, `ft.Icons.*`, `await control.focus()` via `page.run_task` when live | Legacy lowercase `ft.border` / `ft.padding`, `ft.ElevatedButton`, or unawaited async `control.focus()` calls |

## Core Patterns

### 0. Query `flet-mcp` Before Changing Flet APIs

Before adding or modifying any Flet `1.1.4` control, service, dataclass, theme token, icon, or event signature, verify it against the project's registered `flet-mcp` server (`uv run flet mcp` with `FLET_MCP_ENABLE_EXAMPLES=1`, `FLET_MCP_ENABLE_DOCS=0`, and `protocol: "legacy"` in [opencode.json](../../../opencode.json)):

- Call `tools["flet"].get_api(name)` first via `execute` — it is the cheapest verifier, and a not-found result is definitive.
- Methods marked `"async": true` in the `flet-mcp` response must be awaited inside an `async def` handler (or scheduled via `page.run_task`).
- Check the `"package"` field; anything other than `"flet"` requires adding that dependency via `uv add` before importing.
- Use `flet-mcp` enum and example tools when checking `ft.Colors.*`, `ft.Icons.*`, `ft.ScrollMode.*`, or canonical widget usage.

### 1. Passive Views & Thread-Safe Targeted Updates

Delegate all disk, network, and ledger work to headless services; marshal completion back to the UI loop and check mount state before calling `.update()`.

```python
def _apply_mounted_update(self, control: ft.Control) -> None:
    """Update a single Flet 1.1.4 control only while attached to a live page."""
    if getattr(control, "page", None) is not None:
        control.update()


def _on_refresh_clicked(self, _e: ft.ControlEvent) -> None:
    if self._is_refreshing:
        return
    self._is_refreshing = True
    self._refresh_button.disabled = True
    self._progress_bar.value = None  # Explicit indeterminate only while active
    self._progress_bar.visible = True
    self._status_text.value = "Refreshing destinations..."
    for ctrl in (self._refresh_button, self._progress_bar, self._status_text):
        self._apply_mounted_update(ctrl)

    self.app.coordinator.run_background_task(
        self.app.sync_ledger_service.list_destinations,
        page=self.page,
        on_complete=self._on_refresh_complete,
        on_error=self._on_refresh_error,
    )


def _on_refresh_complete(self, destinations: list[str]) -> None:
    self._is_refreshing = False
    self._refresh_button.disabled = False
    self._progress_bar.value = 0.0  # Mandatory terminal idle reset
    self._progress_bar.visible = False
    self._status_text.value = f"Loaded {len(destinations)} destination(s)."
    self._render_destination_rows(destinations)
    for ctrl in (
        self._destinations_column,
        self._refresh_button,
        self._progress_bar,
        self._status_text,
    ):
        self._apply_mounted_update(ctrl)
```

Why: `PipelineCoordinator.run_background_task` executes via `page.run_task` when a live Flet loop is running and deterministically inline in headless tests. Checking `control.page is not None` prevents `RuntimeError` when a user switches tabs mid-flight.

### 2. Focus-Safe Inline Creation & Playwright Semantics

Keep input fields mounted across submissions and ensure every clickable widget exposes a distinct semantic name for `tests/e2e/gui/` (`flt-semantics`).

```python
self._create_field = ft.TextField(
    label="New destination name",
    hint_text="Enter notebook or vault name",
    expand=True,
    on_submit=self._on_create_submitted,
)
self._create_button = ft.FilledButton(
    content="Add Destination",
    icon=ft.Icons.ADD,
    tooltip="Create and select this destination",
    on_click=self._on_create_clicked,
)
```

For selectable list items, prefer `ft.ListTile` or a container wrapping semantic text plus an explicit `semantics_label`:

```python
ft.Container(
    content=ft.Row(
        [ft.Icon(ft.Icons.BOOK_OUTLINED, size=18), ft.Text(name, expand=True)], spacing=8
    ),
    semantics_label=f"Select destination {name}",
    tooltip=f"Select {name}",
    padding=ft.Padding.symmetric(horizontal=16, vertical=8),
    border_radius=8,
    ink=True,
    on_click=lambda _e, target=name: self._select_destination(target),
)
```

Why: Giving both the `TextField` and the submit `Button` the same `"Create New"` label causes Playwright's `get_by_role` / `get_by_label` matchers to collide, while rebuilding the parent view clears text input focus mid-typing.

### 3. Material 3 Desktop Scroll & Accessibility Checklist

- **Scrollable root pane:** Host each view inside an `expand=True` outer container and put `scroll=ft.ScrollMode.AUTO` on the primary vertical `ft.Column` so `1280x720` laptop windows scroll all steps cleanly.
- **Spacing & hierarchy:** Use `4, 8, 16, 24, 32` px increments (`spacing=8` inside groups, `16`–`24` between cards), plain-English labels (no internal `UC-*` / `ST-*` codes), and WCAG AA contrast (`ft.Colors.ON_SURFACE` / `ft.Colors.ON_SURFACE_VARIANT` / `ft.Colors.ERROR_CONTAINER`).
- **Keyboard & focus:** Support `on_submit` on single-line inputs; schedule `control.focus()` through `page.run_task(control.focus)` when a live event loop is active rather than calling an unawaited coroutine.

## Common Mistakes

- **Silent infinite spinner:** Passing `progress=None` as a default in status helpers leaves `ft.ProgressBar` looping forever after `Switch Notebook` or errors. Always pass `progress=0.0` on idle/completion/error states.
- **Worker-thread UI crashes:** Spawning `threading.Thread` and calling `control.update()` directly from the worker thread causes intermittent Flet session crashes and test flakiness. Always marshal UI updates through `page.run_task` / `PipelineCoordinator.run_background_task`.
- **View reconstruction on state updates:** Re-instantiating view classes inside `_update_ui()` erases filter inputs, scroll offset, and inline `+ Create New...` text. Cache mounted view controllers and update targeted controls.
- **View-layer business logic:** Importing filesystem walkers or sync engines into `views/` prevents CLI parity and forces UI-coupled tests. Expose pure service methods and call them from thin event handlers.

## E2E & Cross-OS Testing Guardrails (`tests/e2e/gui/`)

- **Conditional companion skills (do NOT blanket-load all):** Always use `flet-desktop-ui` + `flet-mcp` for `src/notebookbridge/gui/`, and `playwright-best-practices` for `tests/e2e/gui/`. Load others **only** when triggered:
  - `ux-grill`: mandatory Stage A.2 UX contract before Stage B/C on user-facing flows.
  - `ux-writing`: only when authoring new multi-sentence copy, empty states, or onboarding flows not already locked in `.scratch/ux-spec-<slug>.md`.
  - `refactoring-ui`: only when resolving a P1/P2 spacing, hierarchy, or contrast finding.
  - `ui-ux-pro-max`: only when adding or revising design tokens in `DESIGN.md` (never browse generic style/palette catalogs during routine `Operate`-mode refinements).
  - `imperative-to-declarative-flet`: only when explicitly building or porting `@ft.component` / `@ft.observable` modules (default NotebookBridge views use imperative targeted `.update()`).
  - `webapp-testing`: only for ad-hoc standalone browser debugging scripts outside `tests/e2e/gui/`.
  - `impeccable`: use only `Operate` mode plus `reference/shape.md`, `reference/harden.md`, and `reference/critique.md` rubrics. Do **not** invoke web-only commands (`impeccable live`, `generate`, `detect`, or `shot`) on Flet desktop views — use `uv run scripts/capture_gui_snapshots.py`.
- **Real user interactions:** Use viewport-safe Playwright interactions (`scroll_into_view_if_needed()`, real clicks, real keyboard typing with value persistence checks) and assert non-zero `bounding_box()` dimensions. Never use `el.evaluate("el => el.click()")` bypasses or canvas-only `scrollWidth` overflow checks.
- **Visual & cross-OS parity:** Inspect visual screenshots at desktop (`1280x720` / `1280x800`), compact (`960x640`), and mobile viewports. Use `Path.resolve()` with OS-agnostic path regex assertions and cross-platform temp-file replacement patterns.
- **Blocking Vision Goldfish Gate (`verification-before-completion` — Canonical Definition):** Any change touching `src/notebookbridge/gui/` MUST run `uv run scripts/capture_gui_snapshots.py` (1280x720 + 960x640, Light + Dark Material 3 themes, Empty + Stressed/Error states across all 5 destinations, 3 wizard steps, and open modals) writing into `/tmp/opencode-$USER/gui-snapshots/` (or an explicit `--output-dir` if needed; avoid assuming `/tmp/opencode/` is writable). Dispatch a read-only Vision Goldfish subagent (`dispatching-parallel-agents`) to inspect every PNG against `DESIGN.md` (`Operate` mode — refinement preserves existing layout identity, copy, and out-of-scope controls), `flet-desktop-ui`, and Impeccable's **P0–P3 Critique/Audit Rubric** (`.opencode/skills/impeccable/reference/critique.md`):
  - **P0 (blocking):** broken flow, unreadable contrast (including Dark Mode `#121212` surfaces), clipped/inaccessible action, leaked technical jargon or raw tracebacks.
  - **P1 (blocking):** grey/collapsed `<48px` inputs, clipped buttons at `960x640` without visible scrollbar, truncated Source Preview panes, overlapping modal controls, major layout/focus defect, or unrequested redesign drift.
  - **P2 (non-blocking):** spacing/hierarchy/copy friction — log to `docs/backlog/tech-debt-register.md`.
  - **P3 (non-blocking):** minor visual refinement — log to `docs/backlog/tech-debt-register.md`.
  - Fail the gate on any **P0** or **P1** finding.
- **Blocking Functional Click-Through Gate (`verification-before-completion`):** Any change touching `src/notebookbridge/gui/` MUST verify real end-to-end functionality before claiming completion:
  1. Zero uncaught browser console errors, page errors, or server stderr tracebacks during live Playwright runs.
  2. Every interactive control in the touched view is exercised with a real user action asserting an observable state change (never just `is_visible()`).
  3. Zero swallowed harness warnings: run `uv run scripts/capture_gui_snapshots.py --strict` for verification gates.
  4. Verify persisted outcome on disk / `config.json` / `sync_ledger.json` for every Tier 1 mutating action.
- **Blocking Use-Case Journey & E2E Sync Gate (`verification-before-completion`):** Any change touching `src/notebookbridge/gui/` that adds or alters a user flow, modal, edge case, or exception/recovery path MUST: (1) walk step-by-step as a user in live Playwright through every touched use case (happy path, key edge cases, and exceptional/recovery paths — verifying real clicks, persisted outcomes, plain-English error messages, and clean recovery, not just static pixels); (2) update the matching `tests/e2e/gui/` BDD scenario and `scripts/capture_gui_snapshots.py` fixture/state; and (3) include a compact traceability table before claiming completion: `Use Case / Edge / Exception` -> `BDD test` -> `Playwright E2E` -> `Vision Goldfish PNG(s)`. Fail completion if any row is missing or stale.
- **Local CI E2E recreation & parity disclosure:** Recreate GUI E2E failures locally with `uv run pytest -v --tb=short -m gui_e2e` (5x repeat via `-p randomly --count=5`). Before pushing changes to `tests/e2e/gui/`, disclose what passed locally vs. what relies on `windows-latest` / `macos-latest`.

## Conditional Companion Reference

- Visual hierarchy/spacing fixes (P1/P2 findings): `refactoring-ui`
- Token/palette additions to `DESIGN.md` only: `ui-ux-pro-max`
- New multi-sentence copy, empty states, or onboarding strings: `ux-writing`
- E2E selector, a11y, and visual test rules: `playwright-best-practices`
- Ad-hoc Playwright debugging outside `tests/e2e/gui/`: `webapp-testing`
- Declarative `@ft.component` / `@ft.observable` porting only: `imperative-to-declarative-flet`
