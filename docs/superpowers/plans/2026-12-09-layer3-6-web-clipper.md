# Epic 3.6 Implementation Plan: Lightweight Web Clipper Endpoint

**Goal:** Implement a background HTTP endpoint listener `/api/clip` for web browser extensions and bookmarklets.

## Target Branch & Worktree
- Branch: `feat/layer3-6-web-clipper`
- Worktree Directory: `../NotebookLM-layer3-6-web-clipper`

## Target Files
- [src/notebooklm/adapters/web_clipper.py](../../../src/notebookbridge/adapters/web_clipper.py)
- [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py)
- [tests/features/28_web_clipper.feature](../../../tests/features/28_web_clipper.feature)
- [tests/step_defs/test_28_web_clipper.py](../../../tests/step_defs/test_28_web_clipper.py)

## Implementation Steps

### Task 1: BDD Specifications
- Write [tests/features/28_web_clipper.feature](../../../tests/features/28_web_clipper.feature) covering:
  - Clipping web page payload with auth token verification.
  - HTML content cleaning and auto-staging into IngestionState.
  - Health check endpoint `/api/health`.
  - Rejection of unauthorized or invalid payloads.

### Task 2: Web Clipper Adapter Implementation
- Create [src/notebooklm/adapters/web_clipper.py](../../../src/notebookbridge/adapters/web_clipper.py):
  - `ClipperPayload` dataclass (`url`, `title`, `content`, `tags`, `auth_token`, `metadata`).
  - `WebClipperHandler` HTTP request handler processing `/api/clip` and `/api/health`.
  - `WebClipperEndpoint` server wrapper providing `start()`, `stop()`, `is_running()`, `handle_clip_request(payload_dict)`.
- Export `WebClipperEndpoint` and `ClipperPayload` in [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py).

### Task 3: Step Definitions & Verification
- Create [tests/step_defs/test_28_web_clipper.py](../../../tests/step_defs/test_28_web_clipper.py).
- Run verification gates: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.
