"""Zero-API-key public media discovery and playlist/feed expansion service."""

from __future__ import annotations

import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

import httpx
from bs4 import BeautifulSoup

if TYPE_CHECKING:
    from collections.abc import Callable

DEFAULT_HTTP_TIMEOUT_SECONDS = 10.0
DEFAULT_USER_AGENT = "NotebookBridge/1.0 (+https://github.com/markmaxey/notebookbridge)"

VIMEO_ID_REGEX = re.compile(r"vimeo\.com/(?:video/)?(\d+)")
YOUTUBE_ID_REGEX = re.compile(r"(?:v=|/embed/|/shorts/|youtu\.be/)([a-zA-Z0-9_-]{11})")


@dataclass(frozen=True)
class MediaDiscoveryItem:
    """Normalized metadata for a discovered public video or podcast episode."""

    item_id: str
    title: str
    url: str
    source_type: Literal["youtube", "vimeo", "podcast"]
    duration_label: str
    published_at: str
    description: str
    thumbnail_url: str = ""
    enclosure_url: str = ""


def _default_fetcher(url: str) -> str:
    """Fetch public text/HTML/JSON/XML over HTTP without API keys."""
    response = httpx.get(
        url,
        timeout=DEFAULT_HTTP_TIMEOUT_SECONDS,
        follow_redirects=True,
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )
    response.raise_for_status()
    return response.text


def _extract_json_object_after(text: str, marker: str) -> dict[str, Any] | None:
    """Extract the first JSON object following a marker string using raw_decode."""
    idx = text.find(marker)
    if idx == -1:
        return None
    brace_idx = text.find("{", idx + len(marker))
    if brace_idx == -1:
        return None
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(text, brace_idx)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _extract_yt_text(node: object) -> str:
    """Extract display text from YouTube ytInitialData text nodes."""
    if not isinstance(node, dict):
        return ""
    simple = node.get("simpleText")
    if isinstance(simple, str):
        return simple.strip()
    runs = node.get("runs")
    if isinstance(runs, list):
        parts = [
            str(run.get("text", ""))
            for run in runs
            if isinstance(run, dict) and run.get("text") is not None
        ]
        return "".join(parts).strip()
    return ""


def _walk_dicts_for_keys(node: object, target_keys: set[str]) -> list[tuple[str, dict[str, Any]]]:
    """Recursively collect (key, dict) pairs matching target_keys in order."""
    found: list[tuple[str, dict[str, Any]]] = []
    stack: list[object] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key, val in reversed(list(current.items())):
                if key in target_keys and isinstance(val, dict):
                    found.append((key, val))
                elif isinstance(val, dict | list):
                    stack.append(val)
        elif isinstance(current, list):
            stack.extend(item for item in reversed(current) if isinstance(item, dict | list))
    return found


def _parse_youtube_renderer(renderer: dict[str, Any]) -> MediaDiscoveryItem | None:
    """Convert a YouTube videoRenderer/playlistVideoRenderer dict into MediaDiscoveryItem."""
    video_id = str(renderer.get("videoId") or "").strip()
    if not video_id:
        return None

    title = _extract_yt_text(renderer.get("title")) or f"YouTube Video {video_id}"
    duration_label = _extract_yt_text(renderer.get("lengthText"))
    published_at = _extract_yt_text(renderer.get("publishedTimeText"))

    description = _extract_yt_text(renderer.get("descriptionSnippet"))
    if not description:
        snippets = renderer.get("detailedMetadataSnippets")
        if isinstance(snippets, list) and snippets:
            first = snippets[0]
            if isinstance(first, dict):
                description = _extract_yt_text(first.get("snippetText"))

    thumbnail_url = ""
    thumb_container = renderer.get("thumbnail")
    if isinstance(thumb_container, dict):
        thumbs = thumb_container.get("thumbnails")
        if isinstance(thumbs, list) and thumbs:
            last_thumb = thumbs[-1]
            if isinstance(last_thumb, dict):
                thumbnail_url = str(last_thumb.get("url") or "").strip()

    return MediaDiscoveryItem(
        item_id=video_id,
        title=title,
        url=f"https://www.youtube.com/watch?v={video_id}",
        source_type="youtube",
        duration_label=duration_label,
        published_at=published_at,
        description=description,
        thumbnail_url=thumbnail_url,
    )


def _parse_youtube_html(html_body: str, *, playlist_mode: bool = False) -> list[MediaDiscoveryItem]:
    """Parse YouTube search or playlist HTML via ytInitialData."""
    data = _extract_json_object_after(html_body, "ytInitialData")
    items: list[MediaDiscoveryItem] = []
    seen_ids: set[str] = set()

    if data is not None:
        target_keys = (
            {"playlistVideoRenderer", "gridVideoRenderer", "videoRenderer"}
            if playlist_mode
            else {"videoRenderer"}
        )
        for _key, renderer in _walk_dicts_for_keys(data, target_keys):
            item = _parse_youtube_renderer(renderer)
            if item and item.item_id not in seen_ids:
                seen_ids.add(item.item_id)
                items.append(item)
        if items:
            return items

    soup = BeautifulSoup(html_body, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        match = YOUTUBE_ID_REGEX.search(href)
        if not match:
            continue
        video_id = match.group(1)
        if video_id in seen_ids:
            continue
        seen_ids.add(video_id)
        title = anchor.get_text(strip=True) or f"YouTube Video {video_id}"
        items.append(
            MediaDiscoveryItem(
                item_id=video_id,
                title=title,
                url=f"https://www.youtube.com/watch?v={video_id}",
                source_type="youtube",
                duration_label="",
                published_at="",
                description="",
            )
        )
    return items


def _parse_vimeo_entry(entry: dict[str, Any]) -> MediaDiscoveryItem | None:
    """Convert a JSON-LD or Vimeo API dict into MediaDiscoveryItem."""
    raw_url = str(entry.get("url") or entry.get("link") or "").strip()
    raw_id = str(entry.get("id") or "").strip()
    if not raw_id and raw_url:
        match = VIMEO_ID_REGEX.search(raw_url)
        if match:
            raw_id = match.group(1)
    if not raw_url and raw_id:
        raw_url = f"https://vimeo.com/{raw_id}"
    if not raw_url:
        return None

    item_id = raw_id or raw_url
    title = str(entry.get("name") or entry.get("title") or f"Vimeo Video {item_id}").strip()
    duration_label = str(entry.get("duration") or "").strip()
    published_at = str(entry.get("uploadDate") or entry.get("created_time") or "").strip()
    description = str(entry.get("description") or "").strip()
    thumbnail_url = str(entry.get("thumbnailUrl") or "").strip()

    return MediaDiscoveryItem(
        item_id=item_id,
        title=title,
        url=raw_url,
        source_type="vimeo",
        duration_label=duration_label,
        published_at=published_at,
        description=description,
        thumbnail_url=thumbnail_url,
    )


def _parse_vimeo_json_payload(stripped: str) -> list[MediaDiscoveryItem]:
    """Parse raw Vimeo JSON payload into MediaDiscoveryItems."""
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return []

    entries: list[dict[str, Any]] = []
    if isinstance(parsed, dict):
        data_list = parsed.get("data") or parsed.get("clips") or parsed.get("itemListElement")
        if isinstance(data_list, list):
            entries = [e for e in data_list if isinstance(e, dict)]
        elif parsed.get("url") or parsed.get("name"):
            entries = [parsed]
    elif isinstance(parsed, list):
        entries = [e for e in parsed if isinstance(e, dict)]

    return _collect_vimeo_entries(entries)


def _collect_vimeo_entries(entries: list[dict[str, Any]]) -> list[MediaDiscoveryItem]:
    """Deduplicate and convert Vimeo entry dicts into MediaDiscoveryItems."""
    items: list[MediaDiscoveryItem] = []
    seen_urls: set[str] = set()
    for entry in entries:
        item = _parse_vimeo_entry(entry)
        if item and item.url not in seen_urls:
            seen_urls.add(item.url)
            items.append(item)
    return items


def _parse_vimeo_json_ld(soup: BeautifulSoup) -> list[MediaDiscoveryItem]:
    """Parse JSON-LD script tags from Vimeo HTML."""
    candidates: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text()
        if not raw_json:
            continue
        try:
            ld_data = json.loads(raw_json)
        except json.JSONDecodeError:
            continue
        if isinstance(ld_data, dict):
            if isinstance(ld_data.get("itemListElement"), list):
                candidates.extend(el for el in ld_data["itemListElement"] if isinstance(el, dict))
            else:
                candidates.append(ld_data)
        elif isinstance(ld_data, list):
            candidates.extend(el for el in ld_data if isinstance(el, dict))
    return _collect_vimeo_entries(candidates)


def _parse_vimeo_anchor_links(soup: BeautifulSoup) -> list[MediaDiscoveryItem]:
    """Fallback parser for Vimeo video anchor links."""
    items: list[MediaDiscoveryItem] = []
    seen_urls: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        match = re.search(r"^(?:https?://vimeo\.com)?/(\d+)$", href)
        if not match:
            continue
        vid = match.group(1)
        full_url = f"https://vimeo.com/{vid}"
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        items.append(
            MediaDiscoveryItem(
                item_id=vid,
                title=anchor.get_text(strip=True) or f"Vimeo Video {vid}",
                url=full_url,
                source_type="vimeo",
                duration_label="",
                published_at="",
                description="",
            )
        )
    return items


def _parse_vimeo_payload(payload: str) -> list[MediaDiscoveryItem]:
    """Parse Vimeo HTML (JSON-LD / links) or JSON payload into MediaDiscoveryItems."""
    stripped = payload.strip()
    if stripped.startswith(("{", "[")):
        items = _parse_vimeo_json_payload(stripped)
        if items:
            return items

    soup = BeautifulSoup(payload, "html.parser")
    ld_items = _parse_vimeo_json_ld(soup)
    if ld_items:
        return ld_items

    return _parse_vimeo_anchor_links(soup)


def _parse_itunes_podcast_json(payload: str) -> list[MediaDiscoveryItem]:
    """Parse Apple iTunes Search API JSON into MediaDiscoveryItem list."""
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, dict):
        return []
    results = data.get("results")
    if not isinstance(results, list):
        return []

    items: list[MediaDiscoveryItem] = []
    for entry in results:
        if not isinstance(entry, dict):
            continue
        feed_url = str(entry.get("feedUrl") or entry.get("collectionViewUrl") or "").strip()
        if not feed_url:
            continue
        item_id = str(entry.get("collectionId") or entry.get("trackId") or feed_url).strip()
        title = str(entry.get("collectionName") or entry.get("trackName") or "Podcast Feed").strip()
        track_count = entry.get("trackCount")
        duration_label = f"{track_count} eps" if isinstance(track_count, int) else ""
        published_at = str(entry.get("releaseDate") or "").strip()
        description = str(entry.get("primaryGenreName") or "").strip()
        thumbnail_url = str(entry.get("artworkUrl600") or entry.get("artworkUrl100") or "").strip()
        items.append(
            MediaDiscoveryItem(
                item_id=item_id,
                title=title,
                url=feed_url,
                source_type="podcast",
                duration_label=duration_label,
                published_at=published_at,
                description=description,
                thumbnail_url=thumbnail_url,
                enclosure_url=feed_url,
            )
        )
    return items


def _parse_rss_item_node(node: ET.Element, idx: int, feed_url: str) -> MediaDiscoveryItem:
    """Parse a single RSS <item> element into a MediaDiscoveryItem."""
    fields: dict[str, str] = {
        "title": "",
        "link": "",
        "guid": "",
        "pub_date": "",
        "duration": "",
        "description": "",
        "enclosure_url": "",
    }
    simple_tags = {
        "title": "title",
        "link": "link",
        "guid": "guid",
        "pubdate": "pub_date",
        "duration": "duration",
    }

    for child in node:
        tag_lower = child.tag.lower()
        text = (child.text or "").strip()
        if tag_lower.endswith("enclosure"):
            fields["enclosure_url"] = child.attrib.get("url", "").strip()
            continue
        if (tag_lower.endswith(("description", "encoded"))) and text and not fields["description"]:
            fields["description"] = BeautifulSoup(text, "html.parser").get_text(
                separator=" ", strip=True
            )
            continue
        for suffix, key in simple_tags.items():
            if tag_lower.endswith(suffix) and not fields[key]:
                fields[key] = text
                break

    item_url = fields["link"] or fields["enclosure_url"] or feed_url
    item_id = fields["guid"] or fields["enclosure_url"] or fields["link"] or f"ep_{idx}"
    return MediaDiscoveryItem(
        item_id=item_id,
        title=fields["title"] or f"Episode {idx}",
        url=item_url,
        source_type="podcast",
        duration_label=fields["duration"],
        published_at=fields["pub_date"],
        description=fields["description"],
        enclosure_url=fields["enclosure_url"],
    )


def _parse_rss_feed(rss_xml: str, feed_url: str = "") -> list[MediaDiscoveryItem]:
    """Parse podcast RSS XML feed into 1 MediaDiscoveryItem per <item>."""
    if not rss_xml or not rss_xml.strip():
        return []
    try:
        root = ET.fromstring(rss_xml)  # noqa: S314
    except ET.ParseError:
        return []

    channel = root.find("channel")
    item_nodes = root.findall(".//item") if channel is None else channel.findall("item")
    return [_parse_rss_item_node(node, idx, feed_url) for idx, node in enumerate(item_nodes, 1)]


class MediaDiscoveryService:
    """Zero-API-key media search and playlist/RSS feed expansion service."""

    def search_public_media(
        self,
        query: str,
        *,
        platform: Literal["all", "youtube", "vimeo", "podcast"] = "all",
        max_results: int = 10,
        fetcher: Callable[[str], str] | None = None,
    ) -> list[MediaDiscoveryItem]:
        """Search public YouTube, Vimeo, and Apple Podcast feeds without API keys."""
        cleaned = query.strip()
        if not cleaned or max_results <= 0:
            return []

        fetch = fetcher or _default_fetcher
        encoded = urllib.parse.quote_plus(cleaned)
        collected: list[MediaDiscoveryItem] = []

        if platform in ("all", "youtube"):
            try:
                yt_html = fetch(f"https://www.youtube.com/results?search_query={encoded}")
                collected.extend(_parse_youtube_html(yt_html, playlist_mode=False))
            except (httpx.HTTPError, OSError, ValueError):
                pass

        if platform in ("all", "vimeo"):
            try:
                vimeo_html = fetch(f"https://vimeo.com/search?q={encoded}")
                collected.extend(_parse_vimeo_payload(vimeo_html))
            except (httpx.HTTPError, OSError, ValueError):
                pass

        if platform in ("all", "podcast"):
            try:
                itunes_url = (
                    f"https://itunes.apple.com/search?media=podcast"
                    f"&limit={max_results}&term={encoded}"
                )
                itunes_json = fetch(itunes_url)
                collected.extend(_parse_itunes_podcast_json(itunes_json))
            except (httpx.HTTPError, OSError, ValueError):
                pass

        return collected[:max_results]

    def expand_playlist_or_feed(
        self,
        url: str,
        *,
        max_items: int | None = None,
        fetcher: Callable[[str], str] | None = None,
    ) -> list[MediaDiscoveryItem]:
        """Expand a YouTube playlist/channel, Vimeo showcase, or Podcast RSS feed 1:1 per item."""
        cleaned = url.strip()
        if not cleaned or (max_items is not None and max_items <= 0):
            return []

        fetch = fetcher or _default_fetcher

        if cleaned.startswith(("<", "<?xml")):
            items = _parse_rss_feed(cleaned)
        elif _is_youtube_collection_url(cleaned):
            try:
                html_body = fetch(cleaned)
                items = _parse_youtube_html(html_body, playlist_mode=True)
            except (httpx.HTTPError, OSError, ValueError):
                items = []
        elif _is_vimeo_collection_url(cleaned):
            try:
                payload = fetch(cleaned)
                items = _parse_vimeo_payload(payload)
            except (httpx.HTTPError, OSError, ValueError):
                items = []
        else:
            try:
                rss_payload = fetch(cleaned)
                items = _parse_rss_feed(rss_payload, feed_url=cleaned)
            except (httpx.HTTPError, OSError, ValueError):
                items = []

        if max_items is not None and max_items > 0:
            return items[:max_items]
        return items


def _is_youtube_collection_url(url: str) -> bool:
    lower = url.lower()
    return ("youtube.com" in lower or "youtu.be" in lower) and (
        "playlist" in lower
        or "list=" in lower
        or "/@" in lower
        or "/channel/" in lower
        or "/c/" in lower
    )


def _is_vimeo_collection_url(url: str) -> bool:
    lower = url.lower()
    return "vimeo.com" in lower and (
        "/showcase/" in lower or "/album/" in lower or "/channels/" in lower
    )
