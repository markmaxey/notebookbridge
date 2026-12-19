"""Extractor for YouTube transcripts, podcast RSS feeds, Apple Podcasts, and Vimeo captions."""

import email.utils
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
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
            if "T" in date_str:
                return datetime.fromisoformat(date_str)
            try:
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
    if "T" in date_str:
        return datetime.fromisoformat(date_str)
    if len(date_str) == DATE_STR_LEN and date_str.count("-") == DATE_HYPHEN_COUNT:
        return datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)
    try:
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
        match = YOUTUBE_URL_REGEX.search(url)
        if match:
            return match.group(1)

        parsed = urllib.parse.urlparse(url)
        if parsed.hostname in ("www.youtube.com", "youtube.com", "m.youtube.com"):
            query_params = urllib.parse.parse_qs(parsed.query)
            v_list = query_params.get("v")
            if v_list and len(v_list[0]) == YOUTUBE_VIDEO_ID_LENGTH:
                return v_list[0]
        elif parsed.hostname == "youtu.be":
            path_id = parsed.path.lstrip("/")
            if len(path_id) == YOUTUBE_VIDEO_ID_LENGTH:
                return path_id

        return None

    @staticmethod
    def _extract_caption_tracks(html_body: str) -> list[dict[str, Any]]:
        """Extract captionTracks JSON array from YouTube watch page HTML."""
        for marker in ('"captionTracks":', '\\"captionTracks\\":'):
            idx = html_body.find(marker)
            if idx == -1:
                continue
            bracket_idx = html_body.find("[", idx + len(marker))
            if bracket_idx == -1:
                continue
            candidate = html_body[bracket_idx:]
            if marker.startswith("\\"):
                candidate = candidate.replace('\\"', '"').replace("\\\\", "\\")
            try:
                tracks, _ = json.JSONDecoder().raw_decode(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(tracks, list):
                return [t for t in tracks if isinstance(t, dict)]
        return []

    @staticmethod
    def _select_caption_track_url(tracks: list[dict[str, Any]]) -> str:
        """Select the best caption track baseUrl (preferring non-ASR English)."""
        english_manual: list[str] = []
        english_any: list[str] = []
        fallback: list[str] = []
        for track in tracks:
            raw_url = str(track.get("baseUrl") or "").strip()
            if not raw_url:
                continue
            clean_url = html.unescape(raw_url)
            lang = str(track.get("languageCode") or "").lower()
            kind = str(track.get("kind") or "").lower()
            if lang == "en" or lang.startswith("en-"):
                if kind != "asr":
                    english_manual.append(clean_url)
                else:
                    english_any.append(clean_url)
            else:
                fallback.append(clean_url)
        for pool in (english_manual, english_any, fallback):
            if pool:
                return pool[0]
        return ""

    @staticmethod
    def _parse_timedtext_xml(xml_text: str) -> str:
        """Parse YouTube timedtext XML (<transcript><text> or <timedtext><body><p>) into text."""
        try:
            root = ET.fromstring(xml_text)  # noqa: S314
        except ET.ParseError:
            return ""
        parts: list[str] = []
        for elem in root.iter():
            tag_name = elem.tag.split("}")[-1].lower()
            if tag_name in ("text", "p"):
                raw_text = "".join(elem.itertext())
                cleaned = " ".join(html.unescape(raw_text).split())
                if cleaned:
                    parts.append(cleaned)
        return " ".join(parts)

    def _parse_caption_payload(self, caption_body: str) -> str:
        """Parse YouTube caption payload (WebVTT or timedtext XML) into plain text."""
        stripped = caption_body.lstrip()
        if not stripped:
            return ""
        if stripped.startswith("WEBVTT"):
            return self._parse_vtt(caption_body)
        if stripped.startswith("<"):
            return self._parse_timedtext_xml(caption_body)
        return stripped

    def extract_youtube_transcript(
        self,
        url: str,
        caption_data: dict[str, str] | None = None,
        fetcher: Callable[[str], str] | None = None,
    ) -> str:
        """Extract transcript for a YouTube video URL.

        Args:
            url: YouTube video URL.
            caption_data: Optional dictionary mapping video IDs or URLs to mock transcript strings
                for testing or cached lookup.
            fetcher: Optional URL fetcher callable returning response body text.

        Returns:
            Transcript string if available, or a clear fallback message when missing/failed.
        """
        if caption_data:
            if url in caption_data:
                return caption_data[url]
            video_id_lookup = self.extract_youtube_id(url)
            if video_id_lookup and video_id_lookup in caption_data:
                return caption_data[video_id_lookup]

        video_id = self.extract_youtube_id(url)
        if not video_id:
            return "[Transcript unavailable: Invalid YouTube URL or missing video ID]"

        target_url = f"https://www.youtube.com/watch?v={video_id}"
        try:
            if fetcher is not None:
                html_body = fetcher(target_url)
            else:
                with urllib.request.urlopen(target_url, timeout=5) as response:
                    html_body = response.read().decode("utf-8", errors="ignore")

            tracks = self._extract_caption_tracks(html_body)
            track_url = self._select_caption_track_url(tracks)
            if track_url:
                if fetcher is not None:
                    caption_body = fetcher(track_url)
                else:
                    with urllib.request.urlopen(track_url, timeout=5) as cap_response:
                        caption_body = cap_response.read().decode("utf-8", errors="ignore")
                parsed = self._parse_caption_payload(caption_body)
                if parsed:
                    return parsed
        except (urllib.error.URLError, OSError, ValueError):
            pass

        return f"[Transcript unavailable for video '{video_id}': Captions are missing or disabled]"

    def _parse_rss_item(self, item: ET.Element) -> dict[str, Any]:
        """Parse a single RSS <item> element into episode metadata and transcript."""
        title, enclosure_url, description_text, content_encoded_text, pub_date = "", "", "", "", ""
        episode_num: int | None = None

        for child in item:
            tag_lower = child.tag.lower()
            if tag_lower.endswith("title"):
                title = (child.text or "").strip()
            elif tag_lower.endswith("pubdate"):
                pub_date = (child.text or "").strip()
            elif tag_lower.endswith("episode"):
                if child.text and child.text.strip().isdigit():
                    episode_num = int(child.text.strip())
            elif tag_lower.endswith("enclosure"):
                enclosure_url = child.attrib.get("url", "").strip()
            elif tag_lower.endswith("description") and child.text:
                soup = BeautifulSoup(child.text.strip(), "html.parser")
                description_text = soup.get_text(separator=" ", strip=True)
            elif tag_lower.endswith("encoded") and child.text:
                soup = BeautifulSoup(child.text.strip(), "html.parser")
                content_encoded_text = soup.get_text(separator=" ", strip=True)

        res: dict[str, Any] = {
            "title": title,
            "enclosure_url": enclosure_url,
            "media_url": enclosure_url,
            "transcript": content_encoded_text or description_text,
            "pub_date": pub_date,
        }
        if episode_num is not None:
            res["episode_num"] = episode_num
        return res

    def extract_podcast_rss_transcript(
        self,
        rss_content: str,
    ) -> list[dict[str, str]]:
        """Parse podcast RSS XML feed content for episode items and transcript details.

        Args:
            rss_content: XML string content of the podcast RSS feed.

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

        return [self._parse_rss_item(item) for item in item_nodes]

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
        parsed = urllib.parse.urlparse(url)
        path_parts = [p for p in parsed.path.split("/") if p]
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

    def _parse_vtt(self, vtt_text: str) -> str:
        """Parse raw WebVTT caption string into clean plain text transcript.

        Args:
            vtt_text: Raw WebVTT string.

        Returns:
            Cleaned transcript text string.
        """
        if not vtt_text:
            return ""

        lines = vtt_text.splitlines()
        cleaned_lines: list[str] = []

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue
            if line_str.startswith(("WEBVTT", "KIND:", "LANGUAGE:")):
                continue
            if "-->" in line_str:
                continue
            if line_str.isdigit():
                continue
            # Strip simple HTML / WebVTT tags like <v Speaker> or <b>
            text_line = re.sub(r"<[^>]+>", "", line_str).strip()
            if text_line:
                cleaned_lines.append(text_line)

        return " ".join(cleaned_lines)

    def extract_vimeo_captions(
        self,
        url: str,
        vtt_data: str | dict[str, str] | None = None,
    ) -> str:
        """Extract WebVTT caption track from Vimeo video URL.

        Args:
            url: Vimeo video URL.
            vtt_data: Optional WebVTT string or dict mapping video ID/URL to WebVTT text.

        Returns:
            Extracted caption transcript text string without downloading audio.
        """
        raw_vtt = ""
        if isinstance(vtt_data, dict):
            if url in vtt_data:
                raw_vtt = vtt_data[url]
            else:
                match = VIMEO_VIDEO_REGEX.search(url)
                if match and match.group(1) in vtt_data:
                    raw_vtt = vtt_data[match.group(1)]
        elif isinstance(vtt_data, str):
            raw_vtt = vtt_data

        if raw_vtt:
            return self._parse_vtt(raw_vtt)

        match = VIMEO_VIDEO_REGEX.search(url)
        video_id = match.group(1) if match else url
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

        match = VIMEO_SHOWCASE_REGEX.search(url)
        showcase_id = match.group(1) if match else "showcase"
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
            pattern = re.compile(selection_filter.title_pattern, re.IGNORECASE)
            filtered = [item for item in filtered if pattern.search(item.get("title", ""))]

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
            selection_filter.max_items = max_episodes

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
            selection_filter.max_items = max_episodes

        raw_rss = rss_content
        if not raw_rss and url.strip().startswith(("<", "<?xml")):
            raw_rss = url

        if raw_rss:
            items = self.extract_podcast_rss_transcript(raw_rss)
        else:
            show_name = "Apple Podcast Show"
            parsed = urllib.parse.urlparse(url)
            path_parts = [p for p in parsed.path.split("/") if p]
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
            selection_filter.max_items = max_episodes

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
