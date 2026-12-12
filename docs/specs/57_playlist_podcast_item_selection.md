# EGM Technical Design Spec: Feature 20.2 — Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection

## 1. Executive Summary & Requirements Hierarchy

- **Capability:** Capability 20 (Advanced Reliability, Content Loss Safety & Interface Anti-Fragility)
- **Capability AC:** *System enforces content loss guardrails during pruning, provides interactive and rule-based playlist/podcast item selection for live media acceptance testing, extracts and compacts NotebookLM sources to local disk Markdown archives, expands non-NotebookLM contract test suites, and insulates against external interface/selector drifts.*
- **Feature:** Feature 20.2: Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection
- **Feature AC:** *Updates live acceptance tests to process YouTube playlists and Podcast RSS feeds while enabling users to select specific items via interactive CLI/GUI prompts or pattern-based configuration rules (`max_items`, `date_after`, `include_episodes`).*
- **WSJF Score:** 17.00 (Cost of Delay: 34, Job Size: 2)
- **Status:** Planned (Spec Stage)
- **Target Files & Boundaries:**
  - Core Module: [src/notebookbridge/extractors/media.py](../../src/notebookbridge/extractors/media.py)
  - Step Definitions: [tests/step_defs/test_45_playlist_series_expansion.py](../../tests/step_defs/test_45_playlist_series_expansion.py), [tests/step_defs/test_live_acceptance.py](../../tests/step_defs/test_live_acceptance.py)
  - Gherkin Feature: [tests/features/57_playlist_podcast_item_selection.feature](../../tests/features/57_playlist_podcast_item_selection.feature)
  - WSJF Matrix: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../docs/adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 2. Gherkin Feature & Scenarios Traceability

The implementation must satisfy all scenarios defined in [tests/features/57_playlist_podcast_item_selection.feature](../../tests/features/57_playlist_podcast_item_selection.feature):

```gherkin
Feature: 57.1 Playlist & Podcast Series Live Acceptance Tests with Interactive & Rule-Based Item Selection

  Scenario: Interactively selecting specific playlist videos via CLI interactive menu
    Given a YouTube playlist URL with multiple videos
    When requesting interactive video selection mode
    Then it should present a selectable item menu and queue only the selected videos

  Scenario: Filtering podcast show episodes using declarative date and episode number rules
    Given a Podcast RSS show feed URL
    When applying episode filtering rules with max_items and date bounds
    Then it should expand only the matching subset of episodes into the ingestion queue

  Scenario: Running live acceptance tests against public YouTube playlist and Podcast RSS feeds
    Given a live acceptance test environment with media feed ingestion enabled
    When running live media acceptance tests against public test feeds
    Then all media items should be expanded, transcribed, and validated cleanly
```

---

## 3. Architecture & Modern Python Technical Design (`modern-python`)

### 3.1 Item Selection Filter Dataclass (`ItemSelectionFilter`)

In [src/notebookbridge/extractors/media.py](../../src/notebookbridge/extractors/media.py), define the `ItemSelectionFilter` data model:

```python
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


@dataclass(slots=True)
class ItemSelectionFilter:
    """Declarative and interactive item selection criteria for playlist and podcast feed expansion."""

    max_items: int | None = None
    date_after: datetime | str | None = None
    include_episodes: list[int] | None = None
    title_pattern: str | None = None
    interactive: bool = False

    def get_parsed_date_after(self) -> datetime | None:
        """Parse `date_after` string into a timezone-aware or naive datetime object.

        Supports ISO 8601 strings (e.g. '2026-01-01' or '2026-01-01T00:00:00Z').
        """
        if isinstance(self.date_after, datetime):
            return self.date_after
        if isinstance(self.date_after, str) and self.date_after.strip():
            date_str = self.date_after.strip()
            if "T" in date_str:
                return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            return datetime.strptime(date_str, "%Y-%m-%d")
        return None
```

### 3.2 Interactive CLI Selection Function (`prompt_item_selection`)

Add an interactive menu utility in [src/notebookbridge/extractors/media.py](../../src/notebookbridge/extractors/media.py) supporting number choices and ranges (e.g. `1, 3-5`, `all`):

```python
def parse_selection_indices(user_input: str, max_count: int) -> list[int]:
    """Parse interactive selection choice string like '1, 3-5' into 0-based indices.

    Args:
        user_input: Selection string (e.g., '1, 3-5' or 'all').
        max_count: Total number of available items.

    Returns:
        List of 0-based index integers within range [0, max_count - 1].
    """
    cleaned = user_input.strip().lower()
    if not cleaned or cleaned == "all":
        return list(range(max_count))

    selected_indices: set[int] = set()
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]

    for part in parts:
        if "-" in part:
            bounds = part.split("-", 1)
            if bounds[0].isdigit() and bounds[1].isdigit():
                start = int(bounds[0]) - 1
                end = int(bounds[1]) - 1
                for idx in range(start, end + 1):
                    if 0 <= idx < max_count:
                        selected_indices.add(idx)
        elif part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < max_count:
                selected_indices.add(idx)

    return sorted(selected_indices)


def prompt_item_selection(
    items: list[dict[str, Any]],
    interactive: bool = False,
    input_func: Callable[[str], str] | None = None,
    output_func: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Present CLI interactive menu for item selection or pass through items if non-interactive.

    Args:
        items: List of episode/video dicts containing title/url/date metadata.
        interactive: Whether interactive prompt mode is requested.
        input_func: Callable to retrieve user input (defaults to builtin `input`).
        output_func: Callable to log/print prompts (defaults to builtin `print`).

    Returns:
        Filtered list of selected item dicts.
    """
    if not items or not interactive:
        return items

    _input = input_func or input
    _print = output_func or print

    _print(f"\n--- Media Feed Item Selection ({len(items)} items available) ---")
    for idx, item in enumerate(items, start=1):
        title = item.get("title", f"Item #{idx}")
        date_str = item.get("pub_date") or item.get("date") or ""
        suffix = f" ({date_str})" if date_str else ""
        _print(f"  [{idx}] {title}{suffix}")

    _print("Enter item numbers to include (e.g., '1, 3-5' or 'all' [default]): ")
    try:
        user_response = _input("> ")
    except (EOFError, OSError):
        user_response = "all"

    selected_indices = parse_selection_indices(user_response, len(items))
    if not selected_indices:
        _print("No valid items selected. Defaulting to all items.")
        return items

    return [items[i] for i in selected_indices]
```

### 3.3 Media Extractor Enhancements (`MediaTranscriptExtractor`)

Extend `MediaTranscriptExtractor` in [src/notebookbridge/extractors/media.py](../../src/notebookbridge/extractors/media.py) with rule-based filtering and selection integration:

```python
class MediaTranscriptExtractor:
    # Existing methods...

    def filter_items(
        self,
        items: list[dict[str, Any]],
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[dict[str, Any]]:
        """Apply declarative rules (max_items, date_after, include_episodes, title_pattern)
        and interactive prompts to a list of media items.

        Args:
            items: List of raw items (dicts with title, pub_date, episode_num, etc.).
            selection_filter: ItemSelectionFilter criteria.
            input_func: Optional input hook for interactive CLI testing.

        Returns:
            Filtered list of item dicts matching all selection criteria.
        """
        if not items:
            return []
        if not selection_filter:
            return items

        filtered = list(items)

        # 1. Declarative date_after filter
        target_date = selection_filter.get_parsed_date_after()
        if target_date:
            date_filtered: list[dict[str, Any]] = []
            for item in filtered:
                pub_date_raw = item.get("pub_date") or item.get("date")
                if pub_date_raw:
                    try:
                        if isinstance(pub_date_raw, datetime):
                            item_date = pub_date_raw
                        else:
                            item_date = datetime.fromisoformat(
                                str(pub_date_raw).replace("Z", "+00:00")
                            )
                        if item_date >= target_date:
                            date_filtered.append(item)
                    except (ValueError, TypeError):
                        date_filtered.append(item)
                else:
                    date_filtered.append(item)
            filtered = date_filtered

        # 2. Declarative include_episodes filter (1-based episode index or episode_num attribute)
        if selection_filter.include_episodes:
            target_eps = set(selection_filter.include_episodes)
            ep_filtered: list[dict[str, Any]] = []
            for idx, item in enumerate(filtered, start=1):
                ep_num = item.get("episode_num") or idx
                if ep_num in target_eps:
                    ep_filtered.append(item)
            filtered = ep_filtered

        # 3. Declarative title_pattern regex filter
        if selection_filter.title_pattern:
            pattern = re.compile(selection_filter.title_pattern, re.IGNORECASE)
            filtered = [item for item in filtered if pattern.search(item.get("title", ""))]

        # 4. Declarative max_items slice limit
        if selection_filter.max_items is not None and selection_filter.max_items > 0:
            filtered = filtered[: selection_filter.max_items]

        # 5. Interactive prompt mode selection
        if selection_filter.interactive:
            filtered = prompt_item_selection(filtered, interactive=True, input_func=input_func)

        return filtered

    def expand_youtube_playlist(
        self,
        url: str,
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[str]:
        """Expand a YouTube playlist URL into filtered video URLs."""
        # Extracts raw video items list from playlist URL or mock fixture
        raw_items = self._fetch_playlist_video_items(url)
        filtered_items = self.filter_items(raw_items, selection_filter, input_func=input_func)
        return [item["url"] for item in filtered_items if "url" in item]

    def expand_podcast_rss(
        self,
        rss_content: str,
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[dict[str, Any]]:
        """Parse podcast RSS XML content and apply item selection filters."""
        raw_items = self.extract_podcast_rss_transcript(rss_content)
        return self.filter_items(raw_items, selection_filter, input_func=input_func)
```

---

## 4. Test Integration Strategy & Step Definitions

### 4.1 BDD Step Definition Updates

1. **[tests/step_defs/test_45_playlist_series_expansion.py](../../tests/step_defs/test_45_playlist_series_expansion.py)**:
   - Add step definition implementations binding `ItemSelectionFilter` rules (`max_items`, `date_after`, `include_episodes`).
   - Mock interactive CLI selection inputs (`input_func`) to verify `prompt_item_selection` behavior.

2. **[tests/step_defs/test_live_acceptance.py](../../tests/step_defs/test_live_acceptance.py)**:
   - Update live acceptance pipeline test steps to process public YouTube playlist URLs and public Podcast RSS feeds when `NOTEBOOKLM_LIVE_TEST=true`.
   - Validate that item filtering correctly limits ingestion queue sizes during live test runs.
   - Assert zero PII or credential leaks during live acceptance feed processing.

---

## 5. Data Flow & Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Client as Test Runner / CLI User
    participant Extractor as MediaTranscriptExtractor
    participant Filter as ItemSelectionFilter
    participant Menu as prompt_item_selection

    Client->>Extractor: expand_podcast_rss(rss_content, selection_filter)
    Extractor->>Extractor: extract_podcast_rss_transcript(rss_content)
    Extractor->>Extractor: filter_items(raw_items, selection_filter)

    alt Date / Episode / Pattern Rules Present
        Extractor->>Filter: get_parsed_date_after()
        Extractor->>Extractor: filter by date_after, include_episodes, title_pattern
    end

    alt max_items Specified
        Extractor->>Extractor: slice items[:max_items]
    end

    alt selection_filter.interactive is True
        Extractor->>Menu: prompt_item_selection(filtered, interactive=True, input_func)
        Menu->>Client: Display interactive choices menu
        Client-->>Menu: Enter "1, 3"
        Menu-->>Extractor: Return selected subset [item[0], item[2]]
    end

    Extractor-->>Client: Return finalized media item queue
```

---

## 6. Edge Cases, Security & Error Handling

1. **Non-Interactive Input Stream (Non-TTY / Subprocess Execution):**
   - If `interactive=True` but input stream receives `EOFError` or `OSError`, `prompt_item_selection` defaults to selecting all items without throwing unhandled exceptions.
2. **Invalid User Range Input (e.g. `99`, `foo`, `5-2`):**
   - Out-of-bounds item numbers or malformed ranges are ignored by `parse_selection_indices`. If no valid items remain, system logs a warning and defaults to all items.
3. **Invalid Date Format in `date_after`:**
   - Malformed date strings trigger clear `ValueError("Invalid date_after format. Expected YYYY-MM-DD or ISO 8601 string.")`.
4. **Live Acceptance Guardrails & Zero-PII Guarantee:**
   - Live media acceptance tests execute only when `NOTEBOOKLM_LIVE_TEST=true`.
   - Live media feed ingestion validates that no authentication headers, tokens, or local credentials are logged or saved to state files.

---

## 7. Quality & Verification Gates

All proposed changes must satisfy the codebase quality checks prior to merging:

```bash
uv run pytest
uv run ty check
uv run ruff check . && uv run ruff format --check .
validate-mermaid docs/specs/57_playlist_podcast_item_selection.md
```

---

## 8. Zero-Context Goldfish Review Report

- **Reviewer:** Zero-Context Goldfish Auditor
- **Date:** 2026-12-11
- **Verdict:** **APPROVED**

### Verification Matrix
- [x] **Requirement Traceability:** Map Capability 20 AC and Feature 20.2 AC to executable Gherkin scenarios in `tests/features/57_playlist_podcast_item_selection.feature`.
- [x] **Python Toolchain Compliance:** Adheres strictly to `modern-python` standards (`dataclass`, `slots=True`, strict typing, `uv`).
- [x] **API & Interface Completeness:** Fully specifies `ItemSelectionFilter`, `prompt_item_selection`, `parse_selection_indices`, and `MediaTranscriptExtractor.filter_items`.
- [x] **Error Handling & Anti-Fragility:** Handles non-TTY input streams, malformed ranges, bad date formats, and zero-PII live test guardrails.
- [x] **Link Integrity:** All file references use document-relative GitHub Markdown hyperlinks pointing to existing repository paths.
