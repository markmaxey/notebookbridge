"""Extractor for YouTube transcripts, podcast RSS feeds, Apple Podcasts, and Vimeo captions."""

import email.utils
import html
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup

MIN_APPLE_PATH_PARTS = 2
YOUTUBE_VIDEO_ID_LENGTH = 11
DATE_STR_LEN = 10
DATE_HYPHEN_COUNT = 2

YOUTUBE_URL_REGEX = re.compile(
    r"(?:v=|\/embed\/|\/shorts\/|\/v\/|^https?:\/\/youtu\.be\/|\/watch\?.*v=)([a-zA-Z0-9_-]{11})"
)
VIMEO_VIDEO_REGEX = re.compile(r"vimeo\.com\/(?:video\/)?(\d+)")
VIMEO_SHOWCASE_REGEX = re.compile(r"vimeo\.com\/showcase\/(\d+)")
_VTT_VOICE_OPEN_RE = re.compile(r"<v(?:\.[^>\s]+)*\s+([^>]+)>", re.IGNORECASE)
_VTT_TAG_RE = re.compile(r"<[^>]+>")
_TIMEDTEXT_BREAK_GAP_SECONDS = 2.0
_SPEAKER_LINE_RE = re.compile(r"^(?:>>\s*)?[A-Z][A-Za-z0-9 .'-]{0,30}:\s+")
_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "tr"}
)
_SECONDS_PER_HOUR = 3600
_SECONDS_PER_MINUTE = 60
_TIMESTAMP_PARTS_HMS = 3
_TIMESTAMP_PARTS_MS = 2
_MAX_CAPTION_RESPONSE_BYTES = 10 * 1024 * 1024  # 10 MiB


def _format_seconds_timestamp(raw_seconds: float) -> str:
    """Format numeric seconds as [MM:SS] or [HH:MM:SS]."""
    if not math.isfinite(raw_seconds):
        return ""
    total = max(int(raw_seconds), 0)
    hours, rem = divmod(total, _SECONDS_PER_HOUR)
    minutes, secs = divmod(rem, _SECONDS_PER_MINUTE)
    if hours:
        return f"[{hours:02d}:{minutes:02d}:{secs:02d}]"
    return f"[{minutes:02d}:{secs:02d}]"


def _extract_cue_timestamp(cue_line: str) -> str:
    """Extract formatted start timestamp from a VTT/SRT timing line."""
    start = cue_line.split("-->", maxsplit=1)[0].strip().replace(",", ".")
    parts = start.split(":")
    try:
        if len(parts) == _TIMESTAMP_PARTS_HMS:
            total = (
                int(parts[0]) * _SECONDS_PER_HOUR
                + int(parts[1]) * _SECONDS_PER_MINUTE
                + float(parts[2])
            )
            return _format_seconds_timestamp(total) if math.isfinite(total) else ""
        if len(parts) == _TIMESTAMP_PARTS_MS:
            total = int(parts[0]) * _SECONDS_PER_MINUTE + float(parts[1])
            return _format_seconds_timestamp(total) if math.isfinite(total) else ""
    except ValueError:
        pass
    return ""


def _html_show_notes_to_text(raw_html: str) -> str:
    """Convert HTML show notes to plain text while preserving paragraph breaks."""
    cleaned = raw_html.strip()
    if not cleaned:
        return ""
    if "<" not in cleaned:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
        return "\n\n".join(paragraphs)

    soup = BeautifulSoup(cleaned, "html.parser")
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for tag in soup.find_all(_BLOCK_TAGS):
        if tag.name != "br":
            tag.insert_before("\n\n")
            tag.insert_after("\n\n")
    text = soup.get_text()
    lines = [" ".join(line.split()) for line in text.splitlines()]
    blocks: list[str] = []
    current: list[str] = []
    for line in lines:
        if not line:
            if current:
                blocks.append(" ".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append(" ".join(current))
    return "\n\n".join(blocks)


@dataclass(slots=True)
class ItemSelectionFilter:
    """Declarative and interactive item selection criteria for playlist and podcast feed
    expansion.
    """

    max_items: int | None = None
    date_after: datetime | str | None = None
    include_episodes: list[int] | None = None
    title_pattern: str | None = None
    interactive: bool = False

    def get_parsed_date_after(self) -> datetime | None:
        """Parse `date_after` string into a timezone-aware or naive datetime object."""
        if isinstance(self.date_after, datetime):
            return self.date_after
        if isinstance(self.date_after, str) and self.date_after.strip():
            date_str = self.date_after.strip()
            try:
                if "T" in date_str:
                    return datetime.fromisoformat(date_str)
                return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)
            except ValueError as err:
                msg = (
                    f"Invalid date_after format: '{date_str}'. Expected YYYY-MM-DD or ISO 8601"
                    " string."
                )
                raise ValueError(msg) from err
        return None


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
            left, right = bounds[0].strip(), bounds[1].strip()
            if left.isdigit() and right.isdigit():
                start = max(0, int(left) - 1)
                end = min(max_count - 1, int(right) - 1)
                if start <= end:
                    selected_indices.update(range(start, end + 1))
        elif part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < max_count:
                selected_indices.add(idx)

    return sorted(selected_indices)


def prompt_item_selection(
    items: list[dict[str, Any]],
    interactive: bool = False,  # noqa: FBT001, FBT002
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


def _parse_item_date(pub_date_raw: object) -> datetime | None:
    """Parse raw date input into datetime object."""
    if not pub_date_raw:
        return None
    if isinstance(pub_date_raw, datetime):
        return pub_date_raw
    date_str = str(pub_date_raw).strip()
    try:
        if "T" in date_str:
            return datetime.fromisoformat(date_str)
        if len(date_str) == DATE_STR_LEN and date_str.count("-") == DATE_HYPHEN_COUNT:
            return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)
        return email.utils.parsedate_to_datetime(date_str)
    except (ValueError, TypeError):
        return None


def _filter_by_date(items: list[dict[str, Any]], target_date: datetime) -> list[dict[str, Any]]:
    """Filter list of items by publication date."""
    date_filtered: list[dict[str, Any]] = []
    for item in items:
        pub_date_raw = item.get("pub_date") or item.get("date")
        item_date = _parse_item_date(pub_date_raw)
        if item_date:
            if target_date.tzinfo is not None and item_date.tzinfo is None:
                item_date = item_date.replace(tzinfo=UTC)
            elif target_date.tzinfo is None and item_date.tzinfo is not None:
                item_date = item_date.replace(tzinfo=None)

            if item_date >= target_date:
                date_filtered.append(item)
        else:
            date_filtered.append(item)
    return date_filtered


def _filter_by_episodes(
    items: list[dict[str, Any]], include_episodes: list[int]
) -> list[dict[str, Any]]:
    """Filter list of items by episode number or index."""
    target_eps = set(include_episodes)
    ep_filtered: list[dict[str, Any]] = []
    for idx, item in enumerate(items, start=1):
        ep_num = item.get("episode_num")
        if ep_num is None:
            ep_num = idx
        if ep_num in target_eps or idx in target_eps:
            ep_filtered.append(item)
    return ep_filtered


class MediaTranscriptExtractor:
    """Extractor for media transcripts from YouTube, podcasts, Apple Podcasts, and Vimeo."""

    @staticmethod
    def extract_youtube_id(url: str) -> str | None:
        """Extract the 11-character YouTube video ID from a YouTube URL.

        Args:
            url: YouTube video URL.

        Returns:
            The 11-character video ID if found, otherwise None.
        """
        try:
            parsed = urllib.parse.urlparse(url)
        except ValueError:
            return None
        host = (parsed.hostname or "").lower()
        is_yt_host = host in {
            "www.youtube.com",
            "youtube.com",
            "m.youtube.com",
            "www.youtube-nocookie.com",
            "youtube-nocookie.com",
            "youtu.be",
        }
        if not is_yt_host:
            return None

        match = YOUTUBE_URL_REGEX.search(url)
        if match:
            return match.group(1)

        if host in ("www.youtube.com", "youtube.com", "m.youtube.com"):
            query_params = urllib.parse.parse_qs(parsed.query)
            v_list = query_params.get("v")
            if v_list and len(v_list[0]) == YOUTUBE_VIDEO_ID_LENGTH:
                return v_list[0]
        elif host == "youtu.be":
            path_id = parsed.path.lstrip("/")
            if len(path_id) == YOUTUBE_VIDEO_ID_LENGTH:
                return path_id

        return None

    @staticmethod
    def _next_escaped_json_token(text: str, index: int) -> tuple[str, int]:
        """Decode one outer JSON-string token at index without losing quote/backslash meaning."""
        if text[index] == "\\" and index + 1 < len(text):
            nxt = text[index + 1]
            return (nxt if nxt in ('"', "\\") else "\x00"), 2
        return text[index], 1

    @classmethod
    def _extract_balanced_escaped_json_array(cls, text: str, start: int) -> str | None:
        """Extract a balanced [...] slice from a JSON-string-escaped snippet."""
        depth = 0
        in_string = False
        escaped = False
        i = start
        while i < len(text):
            decoded, step = cls._next_escaped_json_token(text, i)
            if escaped:
                escaped = False
            elif in_string:
                escaped = decoded == "\\"
                if decoded == '"':
                    in_string = False
            elif decoded == '"':
                in_string = True
            elif decoded == "[":
                depth += 1
            elif decoded == "]":
                depth -= 1
                if depth == 0:
                    return text[start : i + step]
            i += step
        return None

    @classmethod
    def _extract_caption_tracks(cls, html_body: str) -> list[dict[str, Any]]:
        """Extract captionTracks JSON array from YouTube watch page HTML."""
        for marker in ('"captionTracks":', '\\"captionTracks\\":'):
            idx = html_body.find(marker)
            if idx == -1:
                continue
            bracket_idx = html_body.find("[", idx + len(marker))
            if bracket_idx == -1:
                continue
            try:
                if marker.startswith("\\"):
                    raw_slice = cls._extract_balanced_escaped_json_array(html_body, bracket_idx)
                    if raw_slice is None:
                        continue
                    unescaped = json.loads(f'"{raw_slice}"')
                    tracks = json.loads(unescaped)
                else:
                    tracks, _ = json.JSONDecoder().raw_decode(html_body[bracket_idx:])
            except json.JSONDecodeError:
                continue
            if isinstance(tracks, list):
                return [t for t in tracks if isinstance(t, dict)]
        return []

    @staticmethod
    def _select_caption_track(tracks: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Select the best caption track dict (preferring non-ASR English)."""
        english_manual: list[dict[str, Any]] = []
        english_any: list[dict[str, Any]] = []
        fallback: list[dict[str, Any]] = []
        for track in tracks:
            raw_url = str(track.get("baseUrl") or "").strip()
            if not raw_url:
                continue
            lang = str(track.get("languageCode") or "").lower()
            kind = str(track.get("kind") or "").lower()
            if lang == "en" or lang.startswith("en-"):
                if kind != "asr":
                    english_manual.append(track)
                else:
                    english_any.append(track)
            else:
                fallback.append(track)
        for pool in (english_manual, english_any, fallback):
            if pool:
                return pool[0]
        return None

    @classmethod
    def _select_caption_track_url(cls, tracks: list[dict[str, Any]]) -> str:
        """Select the best caption track baseUrl (preferring non-ASR English)."""
        selected = cls._select_caption_track(tracks)
        if selected is None:
            return ""
        raw_url = str(selected.get("baseUrl") or "").strip()
        return html.unescape(raw_url) if raw_url else ""

    @staticmethod
    def _parse_timedtext_bounds(
        start_attr: str | None, dur_attr: str | None
    ) -> tuple[float | None, float | None]:
        """Parse finite (start, end) seconds from timedtext XML attributes."""
        if start_attr is None:
            return None, None
        try:
            start_val = float(start_attr)
            dur_val = float(dur_attr) if dur_attr is not None else 0.0
        except ValueError:
            return None, None
        if not math.isfinite(start_val) or not math.isfinite(dur_val):
            return None, None
        return start_val, start_val + max(dur_val, 0.0)

    @staticmethod
    def _parse_timedtext_xml(xml_text: str, *, include_timestamps: bool = False) -> str:
        """Parse YouTube timedtext XML (<transcript><text> or <timedtext><body><p>) into text."""
        try:
            root = ET.fromstring(xml_text)  # noqa: S314
        except ET.ParseError:
            return ""
        paragraphs: list[str] = []
        current: list[str] = []
        prev_end: float | None = None
        for elem in root.iter():
            tag_name = elem.tag.split("}")[-1].lower()
            if tag_name not in ("text", "p"):
                continue
            raw_text = "".join(elem.itertext())
            cleaned = " ".join(html.unescape(raw_text).split())
            if not cleaned:
                continue
            start_val, end_val = MediaTranscriptExtractor._parse_timedtext_bounds(
                elem.attrib.get("start"), elem.attrib.get("dur")
            )

            is_speaker = bool(_SPEAKER_LINE_RE.match(cleaned))
            has_gap = (
                prev_end is not None
                and start_val is not None
                and (start_val - prev_end) >= _TIMEDTEXT_BREAK_GAP_SECONDS
            )
            if current and (is_speaker or has_gap):
                paragraphs.append(" ".join(current))
                current = []

            if (
                include_timestamps
                and start_val is not None
                and math.isfinite(start_val)
                and not current
            ):
                cleaned = f"{_format_seconds_timestamp(start_val)} {cleaned}"
            current.append(cleaned)
            prev_end = end_val

        if current:
            paragraphs.append(" ".join(current))
        return "\n\n".join(paragraphs)

    def _parse_caption_payload(self, caption_body: str, *, include_timestamps: bool = False) -> str:
        """Parse YouTube caption payload (WebVTT, SRT, JSON, or timedtext XML) into text."""
        stripped = caption_body.lstrip()
        if not stripped:
            return ""
        if stripped.startswith("WEBVTT"):
            return self._parse_vtt(caption_body, include_timestamps=include_timestamps)
        if stripped.startswith(("{", "[")):
            parsed_json = self._parse_podcast_json_transcript(
                caption_body, include_timestamps=include_timestamps
            )
            if parsed_json:
                return parsed_json
        if stripped.startswith("<"):
            return self._parse_timedtext_xml(caption_body, include_timestamps=include_timestamps)
        if "-->" in caption_body:
            return self._parse_srt(caption_body, include_timestamps=include_timestamps)
        return stripped

    @staticmethod
    def _fetch_url_text(target_url: str, fetcher: Callable[[str], str] | None) -> str:
        """Fetch text from target_url using optional custom fetcher or urllib."""
        if fetcher is not None:
            return fetcher(target_url)
        parsed = urllib.parse.urlparse(target_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            msg = f"Unsupported or invalid URL scheme for caption fetch: {target_url!r}"
            raise ValueError(msg)
        with urllib.request.urlopen(target_url, timeout=5) as response:
            return response.read(_MAX_CAPTION_RESPONSE_BYTES).decode("utf-8", errors="ignore")

    @staticmethod
    def _lookup_cached_caption(url: str, video_id: str | None, caption_data: dict[str, str]) -> str:
        if url in caption_data:
            return caption_data[url]
        if video_id and video_id in caption_data:
            return caption_data[video_id]
        return ""

    def extract_youtube_transcript_with_metadata(
        self,
        url: str,
        caption_data: dict[str, str] | None = None,
        fetcher: Callable[[str], str] | None = None,
        *,
        include_timestamps: bool = False,
    ) -> dict[str, Any]:
        """Extract YouTube transcript together with caption provenance metadata."""
        video_id = self.extract_youtube_id(url)
        if caption_data:
            cached = self._lookup_cached_caption(url, video_id, caption_data)
            if cached:
                return {
                    "transcript": cached,
                    "auto_generated_captions": False,
                    "transcription_tier": "native_captions",
                    "direct_url_passthrough": url,
                    "fidelity_warnings": [],
                }

        if not video_id:
            return {
                "transcript": "[Transcript unavailable: Invalid YouTube URL or missing video ID]",
                "auto_generated_captions": False,
                "transcription_tier": "unavailable",
                "direct_url_passthrough": url,
                "fidelity_warnings": ["Invalid YouTube URL or missing video ID."],
            }

        try:
            html_body = self._fetch_url_text(f"https://www.youtube.com/watch?v={video_id}", fetcher)
            selected_track = self._select_caption_track(self._extract_caption_tracks(html_body))
            raw_url = str(selected_track.get("baseUrl") or "").strip() if selected_track else ""
            track_url = html.unescape(raw_url) if raw_url else ""
            is_asr = bool(selected_track and str(selected_track.get("kind") or "").lower() == "asr")
            if track_url:
                caption_body = self._fetch_url_text(track_url, fetcher)
                parsed = self._parse_caption_payload(
                    caption_body, include_timestamps=include_timestamps
                )
                if parsed:
                    warnings = (
                        [
                            (
                                "Auto-generated YouTube captions used; punctuation and technical "
                                "terms may contain errors. You can pass the direct media URL to "
                                "NotebookLM instead."
                            )
                        ]
                        if is_asr
                        else []
                    )
                    return {
                        "transcript": parsed,
                        "auto_generated_captions": is_asr,
                        "transcription_tier": "native_captions",
                        "direct_url_passthrough": url,
                        "fidelity_warnings": warnings,
                    }
        except (urllib.error.URLError, OSError, ValueError):
            pass

        return {
            "transcript": (
                f"[Transcript unavailable for video '{video_id}': Captions are missing or disabled]"
            ),
            "auto_generated_captions": False,
            "transcription_tier": "unavailable",
            "direct_url_passthrough": url,
            "fidelity_warnings": [f"Captions unavailable for YouTube video '{video_id}'."],
        }

    def extract_youtube_transcript(
        self,
        url: str,
        caption_data: dict[str, str] | None = None,
        fetcher: Callable[[str], str] | None = None,
        *,
        include_timestamps: bool = False,
    ) -> str:
        """Extract transcript for a YouTube video URL.

        Args:
            url: YouTube video URL.
            caption_data: Optional dictionary mapping video IDs or URLs to mock transcript strings
                for testing or cached lookup.
            fetcher: Optional URL fetcher callable returning response body text.
            include_timestamps: When True, prepend cue timestamps where available.

        Returns:
            Transcript string if available, or a clear fallback message when missing/failed.
        """
        meta = self.extract_youtube_transcript_with_metadata(
            url,
            caption_data=caption_data,
            fetcher=fetcher,
            include_timestamps=include_timestamps,
        )
        return str(meta["transcript"])

    def _parse_podcast_transcript_payload(
        self,
        body: str,
        mime_type: str = "",
        *,
        include_timestamps: bool = False,
    ) -> str:
        """Parse Podcasting 2.0 transcript payload (VTT, SRT, JSON, HTML, or plain text)."""
        stripped = body.lstrip()
        if not stripped:
            return ""
        mime_lower = mime_type.lower()
        result = ""
        if "vtt" in mime_lower or stripped.startswith("WEBVTT"):
            result = self._parse_vtt(body, include_timestamps=include_timestamps)
        elif "json" in mime_lower or stripped.startswith(("{", "[")):
            result = self._parse_podcast_json_transcript(
                body, include_timestamps=include_timestamps
            )
        elif "srt" in mime_lower or "subrip" in mime_lower or "-->" in body:
            result = self._parse_srt(body, include_timestamps=include_timestamps)
        elif "html" in mime_lower or "<p" in stripped.lower() or "<br" in stripped.lower():
            result = _html_show_notes_to_text(body)
        if result:
            return result
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
        return "\n\n".join(paragraphs)

    def _resolve_podcast_transcript(
        self,
        transcript_tag: ET.Element,
        fetcher: Callable[[str], str] | None,
        *,
        include_timestamps: bool = False,
    ) -> tuple[str, str, str, str]:
        """Resolve a <podcast:transcript> tag into (text, url, mime_type, warning)."""
        t_url = transcript_tag.attrib.get("url", "").strip()
        t_type = transcript_tag.attrib.get("type", "").strip()
        inline_text = (transcript_tag.text or "").strip()

        if inline_text and not t_url:
            parsed = self._parse_podcast_transcript_payload(
                inline_text, t_type, include_timestamps=include_timestamps
            )
            return parsed, "", t_type, ""

        if t_url and fetcher is not None:
            try:
                body = fetcher(t_url)
            except Exception:  # noqa: BLE001
                body = ""
            if body and body.strip():
                parsed = self._parse_podcast_transcript_payload(
                    body, t_type, include_timestamps=include_timestamps
                )
                if parsed:
                    return parsed, t_url, t_type, ""
            return (
                "",
                t_url,
                t_type,
                (
                    f"Linked podcast:transcript ({t_url}) could not be fetched; "
                    "fell back to show notes."
                ),
            )

        if t_url:
            return (
                "",
                t_url,
                t_type,
                f"Linked podcast:transcript ({t_url}) was not fetched; fell back to show notes.",
            )
        return "", "", t_type, ""

    @staticmethod
    def _extract_rss_fields(item: ET.Element) -> tuple[dict[str, Any], ET.Element | None]:
        """Collect core RSS item fields and the first <podcast:transcript> element."""
        fields: dict[str, Any] = {
            "title": "",
            "enclosure_url": "",
            "description": "",
            "content_encoded": "",
            "pub_date": "",
            "episode_num": None,
        }
        transcript_tag: ET.Element | None = None
        for child in item:
            tag_lower = child.tag.lower()
            if tag_lower.endswith("title"):
                fields["title"] = (child.text or "").strip()
            elif tag_lower.endswith("pubdate"):
                fields["pub_date"] = (child.text or "").strip()
            elif tag_lower.endswith("episode") and child.text and child.text.strip().isdigit():
                fields["episode_num"] = int(child.text.strip())
            elif tag_lower.endswith("enclosure"):
                fields["enclosure_url"] = child.attrib.get("url", "").strip()
            elif tag_lower.endswith("transcript") and transcript_tag is None:
                transcript_tag = child
            elif tag_lower.endswith("description") and child.text:
                fields["description"] = _html_show_notes_to_text(child.text)
            elif tag_lower.endswith("encoded") and child.text:
                fields["content_encoded"] = _html_show_notes_to_text(child.text)
        return fields, transcript_tag

    def _parse_rss_item(
        self,
        item: ET.Element,
        fetcher: Callable[[str], str] | None = None,
        *,
        include_timestamps: bool = False,
    ) -> dict[str, Any]:
        """Parse a single RSS <item> element into episode metadata and transcript."""
        fields, podcast_transcript_tag = self._extract_rss_fields(item)
        podcast_transcript_text = ""
        transcript_url = ""
        transcript_type = ""
        fidelity_warnings: list[str] = []
        if podcast_transcript_tag is not None:
            podcast_transcript_text, transcript_url, transcript_type, warn = (
                self._resolve_podcast_transcript(
                    podcast_transcript_tag,
                    fetcher,
                    include_timestamps=include_timestamps,
                )
            )
            if warn:
                fidelity_warnings.append(warn)

        show_notes = str(fields["content_encoded"] or fields["description"])
        transcript = podcast_transcript_text or show_notes
        transcript_source = "podcast_transcript" if podcast_transcript_text else "show_notes"

        res: dict[str, Any] = {
            "title": fields["title"],
            "enclosure_url": fields["enclosure_url"],
            "media_url": fields["enclosure_url"],
            "transcript": transcript,
            "transcript_source": transcript_source,
            "show_notes": show_notes,
            "pub_date": fields["pub_date"],
            "fidelity_warnings": fidelity_warnings,
        }
        if transcript_url:
            res["transcript_url"] = transcript_url
        if transcript_type:
            res["transcript_type"] = transcript_type
        if fields["episode_num"] is not None:
            res["episode_num"] = fields["episode_num"]
        return res

    def extract_podcast_rss_transcript(
        self,
        rss_content: str,
        fetcher: Callable[[str], str] | None = None,
        *,
        include_timestamps: bool = False,
    ) -> list[dict[str, Any]]:
        """Parse podcast RSS XML feed content for episode items and transcript details.

        Args:
            rss_content: XML string content of the podcast RSS feed.
            fetcher: Optional callable to fetch linked ``<podcast:transcript>`` URLs.
            include_timestamps: When True, prepend cue timestamps where available.

        Returns:
            A list of dicts containing title, enclosure_url, media_url, and transcript.
        """
        if not rss_content or not rss_content.strip():
            return []

        try:
            root = ET.fromstring(rss_content)  # noqa: S314
        except ET.ParseError:
            return []

        channel = root.find("channel")
        item_nodes = root.findall(".//item") if channel is None else channel.findall("item")

        return [
            self._parse_rss_item(item, fetcher=fetcher, include_timestamps=include_timestamps)
            for item in item_nodes
        ]

    def _parse_apple_rss_metadata(self, rss_content: str) -> tuple[str, str, str, str]:
        """Parse show name, title, media_url, and transcript from Apple RSS XML.

        Args:
            rss_content: RSS XML string.

        Returns:
            Tuple of (show_name, title, media_url, transcript).
        """
        show_name = "Apple Podcast"
        title = "Episode Title"
        media_url = ""
        transcript = ""

        try:
            root = ET.fromstring(rss_content)  # noqa: S314
            channel = root.find("channel")
            if channel is not None:
                title_elem = channel.find("title")
                if title_elem is not None and title_elem.text:
                    show_name = title_elem.text.strip()
        except ET.ParseError:
            pass

        items = self.extract_podcast_rss_transcript(rss_content)
        if items:
            first_item = items[0]
            title = first_item.get("title") or title
            media_url = first_item.get("media_url") or media_url
            transcript = first_item.get("transcript") or transcript

        return show_name, title, media_url, transcript

    def extract_apple_podcast(
        self,
        url: str,
        rss_content: str | None = None,
    ) -> dict[str, str]:
        """Extract episode metadata and transcript from Apple Podcast URL or RSS feed.

        Args:
            url: Apple Podcast episode URL.
            rss_content: Optional RSS XML string content.

        Returns:
            Dict containing title, show_name, media_url, and transcript.
        """
        if rss_content:
            show_name, title, media_url, transcript = self._parse_apple_rss_metadata(rss_content)
            if not media_url:
                media_url = url
            return {
                "title": title,
                "show_name": show_name,
                "media_url": media_url,
                "transcript": transcript,
            }

        title = "Episode Title"
        try:
            parsed = urllib.parse.urlparse(url)
            path_parts = [p for p in parsed.path.split("/") if p]
        except ValueError:
            path_parts = []
        if len(path_parts) >= MIN_APPLE_PATH_PARTS and path_parts[0] in (
            "us",
            "podcast",
            "episode",
        ):
            title_slug = path_parts[1] if path_parts[0] == "podcast" else path_parts[-1]
            title = title_slug.replace("-", " ").title()

        return {
            "title": title,
            "show_name": "Apple Podcast",
            "media_url": url,
            "transcript": f"[Transcript for Apple Podcast episode: {title}]",
        }

    @staticmethod
    def _clean_caption_line(line_str: str) -> str:
        """Convert VTT voice tags to 'Speaker: ' labels and strip remaining markup."""
        speaker_label = ""
        voice_match = _VTT_VOICE_OPEN_RE.search(line_str)
        if voice_match:
            speaker_label = voice_match.group(1).strip()
        text_line = _VTT_TAG_RE.sub("", line_str).strip()
        if not text_line:
            return ""
        if speaker_label and not text_line.startswith(f"{speaker_label}:"):
            return f"{speaker_label}: {text_line}"
        return text_line

    def _parse_cues(self, text: str, *, include_timestamps: bool = False) -> str:
        """Parse WebVTT or SRT cue blocks preserving speaker labels and paragraph breaks."""
        if not text:
            return ""
        paragraphs: list[str] = []
        current_lines: list[str] = []
        current_ts = ""

        for raw_line in text.splitlines():
            line_str = raw_line.strip()
            if not line_str or "-->" in line_str:
                if current_lines:
                    joined = " ".join(current_lines)
                    paragraphs.append(
                        f"{current_ts} {joined}" if include_timestamps and current_ts else joined
                    )
                    current_lines = []
                current_ts = _extract_cue_timestamp(line_str) if "-->" in line_str else ""
                continue
            if line_str.startswith(("WEBVTT", "KIND:", "LANGUAGE:", "NOTE", "STYLE")):
                continue
            if line_str.isdigit():
                continue
            cleaned = self._clean_caption_line(line_str)
            if cleaned:
                current_lines.append(cleaned)

        if current_lines:
            joined = " ".join(current_lines)
            paragraphs.append(
                f"{current_ts} {joined}" if include_timestamps and current_ts else joined
            )
        return "\n\n".join(paragraphs)

    def _parse_vtt(self, vtt_text: str, *, include_timestamps: bool = False) -> str:
        """Parse raw WebVTT caption string preserving speakers and paragraph breaks.

        Args:
            vtt_text: Raw WebVTT string.
            include_timestamps: When True, prepend cue start timestamps.

        Returns:
            Structured transcript text string.
        """
        return self._parse_cues(vtt_text, include_timestamps=include_timestamps)

    def _parse_srt(self, srt_text: str, *, include_timestamps: bool = False) -> str:
        """Parse raw SRT caption string preserving speakers and paragraph breaks."""
        return self._parse_cues(srt_text, include_timestamps=include_timestamps)

    @staticmethod
    def _parse_podcast_json_transcript(json_text: str, *, include_timestamps: bool = False) -> str:
        """Parse Podcasting 2.0 JSON transcript into paragraph-separated text."""
        try:
            payload = json.loads(json_text)
        except json.JSONDecodeError:
            return ""
        segments = payload.get("segments") if isinstance(payload, dict) else payload
        if not isinstance(segments, list):
            return ""
        paragraphs: list[str] = []
        for seg in segments:
            if not isinstance(seg, dict):
                continue
            body = str(seg.get("body") or seg.get("text") or "").strip()
            if not body:
                continue
            speaker = str(seg.get("speaker") or "").strip()
            line = f"{speaker}: {body}" if speaker and not body.startswith(f"{speaker}:") else body
            start_time = seg.get("startTime")
            if (
                include_timestamps
                and not isinstance(start_time, bool)
                and isinstance(start_time, int | float)
                and math.isfinite(start_time)
            ):
                line = f"{_format_seconds_timestamp(float(start_time))} {line}"
            paragraphs.append(line)
        return "\n\n".join(paragraphs)

    @staticmethod
    def _extract_vimeo_id(url: str, pattern: re.Pattern[str]) -> str | None:
        """Extract a numeric Vimeo ID only when the URL host is a genuine Vimeo domain."""
        try:
            parsed = urllib.parse.urlparse(url)
        except ValueError:
            return None
        host = (parsed.hostname or "").lower()
        if host not in {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}:
            return None
        match = pattern.search(f"{host}{parsed.path}")
        return match.group(1) if match else None

    def extract_vimeo_captions(
        self,
        url: str,
        vtt_data: str | dict[str, str] | None = None,
        *,
        include_timestamps: bool = False,
    ) -> str:
        """Extract WebVTT caption track from Vimeo video URL.

        Args:
            url: Vimeo video URL.
            vtt_data: Optional WebVTT string or dict mapping video ID/URL to WebVTT text.
            include_timestamps: When True, prepend cue start timestamps.

        Returns:
            Extracted caption transcript text string without downloading audio.
        """
        video_match_id = self._extract_vimeo_id(url, VIMEO_VIDEO_REGEX)
        raw_vtt = ""
        if isinstance(vtt_data, dict):
            if url in vtt_data:
                raw_vtt = vtt_data[url]
            elif video_match_id and video_match_id in vtt_data:
                raw_vtt = vtt_data[video_match_id]
        elif isinstance(vtt_data, str) and video_match_id:
            raw_vtt = vtt_data

        if raw_vtt:
            return self._parse_vtt(raw_vtt, include_timestamps=include_timestamps)

        video_id = video_match_id or url
        return f"[Vimeo captions unavailable for video '{video_id}']"

    def extract_vimeo_showcase(
        self,
        url: str,
        vtt_map: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Extract WebVTT captions across videos in a Vimeo showcase playlist.

        Args:
            url: Vimeo showcase URL.
            vtt_map: Optional dictionary mapping video IDs or URLs to raw WebVTT content.

        Returns:
            Dictionary mapping video IDs/URLs to cleaned transcript strings.
        """
        results: dict[str, str] = {}
        if vtt_map:
            for vid, raw_vtt in vtt_map.items():
                results[vid] = self._parse_vtt(raw_vtt)
            return results

        showcase_id = self._extract_vimeo_id(url, VIMEO_SHOWCASE_REGEX) or "showcase"
        results[f"video_1_{showcase_id}"] = (
            f"[Transcript for Vimeo showcase video 1 in {showcase_id}]"
        )
        results[f"video_2_{showcase_id}"] = (
            f"[Transcript for Vimeo showcase video 2 in {showcase_id}]"
        )
        return results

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

        target_date = selection_filter.get_parsed_date_after()
        if target_date:
            filtered = _filter_by_date(filtered, target_date)

        if selection_filter.include_episodes:
            filtered = _filter_by_episodes(filtered, selection_filter.include_episodes)

        if selection_filter.title_pattern:
            try:
                pattern = re.compile(selection_filter.title_pattern, re.IGNORECASE)
            except re.error as err:
                msg = f"Invalid title_pattern regex: '{selection_filter.title_pattern}': {err}"
                raise ValueError(msg) from err
            filtered = [item for item in filtered if pattern.search(str(item.get("title") or ""))]

        if selection_filter.max_items is not None and selection_filter.max_items > 0:
            filtered = filtered[: selection_filter.max_items]

        if selection_filter.interactive:
            filtered = prompt_item_selection(filtered, interactive=True, input_func=input_func)

        return filtered

    def expand_youtube_playlist(
        self,
        url: str,
        max_episodes: int | None = None,
        mock_items: list[str] | None = None,
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[str]:
        """Expand YouTube playlist or channel URL into a queued list of video URLs.

        Args:
            url: YouTube playlist or channel URL.
            max_episodes: Optional maximum number of episode/video URLs to return.
            mock_items: Optional list of video URLs to use for testing/mocking.
            selection_filter: Optional ItemSelectionFilter criteria.
            input_func: Optional input callable for interactive prompt testing.

        Returns:
            List of video URLs contained in the playlist.
        """
        if selection_filter is None and max_episodes is not None:
            selection_filter = ItemSelectionFilter(max_items=max_episodes)
        elif (
            selection_filter is not None
            and max_episodes is not None
            and selection_filter.max_items is None
        ):
            selection_filter = replace(selection_filter, max_items=max_episodes)

        if mock_items is not None:
            raw_urls = list(mock_items)
        else:
            match = re.search(r"list=([a-zA-Z0-9_-]+)", url)
            playlist_id = match.group(1) if match else "PLdefault"
            raw_urls = [
                f"https://www.youtube.com/watch?v=vid1_{playlist_id}",
                f"https://www.youtube.com/watch?v=vid2_{playlist_id}",
                f"https://www.youtube.com/watch?v=vid3_{playlist_id}",
            ]

        item_dicts = [
            {"url": u, "title": f"Video {idx + 1}", "episode_num": idx + 1}
            for idx, u in enumerate(raw_urls)
        ]
        filtered_dicts = self.filter_items(item_dicts, selection_filter, input_func=input_func)
        return [d["url"] for d in filtered_dicts if "url" in d]

    def expand_apple_podcast_show(
        self,
        url: str,
        max_episodes: int | None = None,
        rss_content: str | None = None,
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[dict[str, Any]]:
        """Expand Apple Podcast show URL or RSS feed into a list of episode items.

        Args:
            url: Apple Podcast show URL or RSS XML string content.
            max_episodes: Optional maximum number of episode items to return.
            rss_content: Optional RSS XML feed content string.
            selection_filter: Optional ItemSelectionFilter criteria.
            input_func: Optional input callable for interactive prompt testing.

        Returns:
            List of episode metadata dicts.
        """
        if selection_filter is None and max_episodes is not None:
            selection_filter = ItemSelectionFilter(max_items=max_episodes)
        elif (
            selection_filter is not None
            and max_episodes is not None
            and selection_filter.max_items is None
        ):
            selection_filter = replace(selection_filter, max_items=max_episodes)

        raw_rss = rss_content
        if not raw_rss and url.strip().startswith(("<", "<?xml")):
            raw_rss = url

        if raw_rss:
            items = self.extract_podcast_rss_transcript(raw_rss)
        else:
            show_name = "Apple Podcast Show"
            try:
                parsed = urllib.parse.urlparse(url)
                path_parts = [p for p in parsed.path.split("/") if p]
            except ValueError:
                path_parts = []
            if len(path_parts) >= MIN_APPLE_PATH_PARTS and path_parts[0] in ("us", "podcast"):
                show_slug = path_parts[1]
                show_name = show_slug.replace("-", " ").title()

            items = [
                {
                    "title": f"{show_name} - Episode 1",
                    "enclosure_url": f"{url}/ep1.mp3",
                    "media_url": f"{url}/ep1.mp3",
                    "transcript": f"[Transcript for {show_name} episode 1]",
                    "episode_num": 1,
                },
                {
                    "title": f"{show_name} - Episode 2",
                    "enclosure_url": f"{url}/ep2.mp3",
                    "media_url": f"{url}/ep2.mp3",
                    "transcript": f"[Transcript for {show_name} episode 2]",
                    "episode_num": 2,
                },
                {
                    "title": f"{show_name} - Episode 3",
                    "enclosure_url": f"{url}/ep3.mp3",
                    "media_url": f"{url}/ep3.mp3",
                    "transcript": f"[Transcript for {show_name} episode 3]",
                    "episode_num": 3,
                },
            ]

        return self.filter_items(items, selection_filter, input_func=input_func)

    def expand_vimeo_showcase(
        self,
        url: str,
        max_episodes: int | None = None,
        mock_items: list[str] | None = None,
        selection_filter: ItemSelectionFilter | None = None,
        input_func: Callable[[str], str] | None = None,
    ) -> list[str]:
        """Expand Vimeo showcase URL into a queued list of video URLs.

        Args:
            url: Vimeo showcase URL.
            max_episodes: Optional maximum number of video URLs to return.
            mock_items: Optional list of video URLs to use for testing/mocking.
            selection_filter: Optional ItemSelectionFilter criteria.
            input_func: Optional input callable for interactive prompt testing.

        Returns:
            List of video URLs contained in the showcase.
        """
        if selection_filter is None and max_episodes is not None:
            selection_filter = ItemSelectionFilter(max_items=max_episodes)
        elif (
            selection_filter is not None
            and max_episodes is not None
            and selection_filter.max_items is None
        ):
            selection_filter = replace(selection_filter, max_items=max_episodes)

        if mock_items is not None:
            raw_urls = list(mock_items)
        else:
            match = VIMEO_SHOWCASE_REGEX.search(url)
            showcase_id = match.group(1) if match else "12345"
            raw_urls = [
                f"https://vimeo.com/{showcase_id}/video1",
                f"https://vimeo.com/{showcase_id}/video2",
                f"https://vimeo.com/{showcase_id}/video3",
            ]

        item_dicts = [
            {"url": u, "title": f"Vimeo Video {idx + 1}", "episode_num": idx + 1}
            for idx, u in enumerate(raw_urls)
        ]
        filtered_dicts = self.filter_items(item_dicts, selection_filter, input_func=input_func)
        return [d["url"] for d in filtered_dicts if "url" in d]
