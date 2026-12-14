# Implementation Plan: Feature 20.2 — Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection

- **Parent Spec:** [docs/specs/57_playlist_podcast_item_selection.md](../../specs/57_playlist_podcast_item_selection.md)
- **Target Feature File:** [tests/features/57_playlist_podcast_item_selection.feature](../../../tests/features/57_playlist_podcast_item_selection.feature)
- **Target Code Files:**
  - [src/notebookbridge/extractors/media.py](../../../src/notebookbridge/extractors/media.py)
  - [tests/step_defs/test_45_playlist_series_expansion.py](../../../tests/step_defs/test_45_playlist_series_expansion.py)
  - [tests/step_defs/test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py)
  - [tests/step_defs/test_57_playlist_podcast_item_selection.py](../../../tests/step_defs/test_57_playlist_podcast_item_selection.py)

---

## User Stories / Step Breakdown

### Story 1: Data Model & Core Selection Engine (`ItemSelectionFilter`, `parse_selection_indices`, `prompt_item_selection`)
- **Task:** Implement `ItemSelectionFilter` dataclass, `parse_selection_indices`, and `prompt_item_selection` in [src/notebookbridge/extractors/media.py](../../../src/notebookbridge/extractors/media.py).
- **Verification:** `uv run pytest tests/test_metadata_utils.py` / new unit step tests.

### Story 2: Extractor Integration & Filtering Engine (`MediaTranscriptExtractor.filter_items`)
- **Task:** Update `MediaTranscriptExtractor` in [src/notebookbridge/extractors/media.py](../../../src/notebookbridge/extractors/media.py) to support `filter_items` (handling `date_after`, `include_episodes`, `title_pattern`, `max_items`, and `interactive`) and update playlist/podcast expansion methods to accept `selection_filter`.
- **Verification:** `uv run pytest tests/step_defs/test_45_playlist_series_expansion.py`

### Story 3: BDD Step Definitions & Feature Coverage
- **Task:** Write/update BDD step definitions in [tests/step_defs/test_57_playlist_podcast_item_selection.py](../../../tests/step_defs/test_57_playlist_podcast_item_selection.py) (and update [tests/step_defs/test_45_playlist_series_expansion.py](../../../tests/step_defs/test_45_playlist_series_expansion.py) and [tests/step_defs/test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py)) for [tests/features/57_playlist_podcast_item_selection.feature](../../../tests/features/57_playlist_podcast_item_selection.feature).
- **Verification:** `uv run pytest tests/step_defs/test_57_playlist_podcast_item_selection.py` and `uv run pytest tests/step_defs/test_live_acceptance.py`

### Story 4: Verification & Quality Gate Validation
- **Task:** Run full quality gate suite (`uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`).
- **Verification:** All tests pass, strict types pass, ruff formatting pass.
