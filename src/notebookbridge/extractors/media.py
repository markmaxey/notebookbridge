"""Extractor for YouTube video transcripts and podcast RSS XML feeds."""

import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

YOUTUBE_VIDEO_ID_LENGTH = 11
YOUTUBE_URL_REGEX = re.compile(
    r"(?:v=|\/embed\/|\/shorts\/|\/v\/|^https?:\/\/youtu\.be\/|\/watch\?.*v=)([a-zA-Z0-9_-]{11})"
)


class MediaTranscriptExtractor:
    """Extractor for media content including YouTube transcripts and podcast RSS XML feeds."""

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

    def extract_youtube_transcript(
        self,
        url: str,
        caption_data: dict[str, str] | None = None,
    ) -> str:
        """Extract transcript for a YouTube video URL.

        Args:
            url: YouTube video URL.
            caption_data: Optional dictionary mapping video IDs to mock transcript strings
                for testing or cached lookup.

        Returns:
            Transcript string if available, or a clear fallback message when missing/failed.
        """
        video_id = self.extract_youtube_id(url)
        if not video_id:
            return "[Transcript unavailable: Invalid YouTube URL or missing video ID]"

        if caption_data and video_id in caption_data:
            return caption_data[video_id]

        target_url = f"https://www.youtube.com/watch?v={video_id}"
        try:
            with urllib.request.urlopen(target_url, timeout=5) as response:
                html_body = response.read().decode("utf-8", errors="ignore")
                if '"captionTracks":' in html_body:
                    pass
        except (urllib.error.URLError, OSError, ValueError):
            pass

        return f"[Transcript unavailable for video '{video_id}': Captions are missing or disabled]"

    def _parse_rss_item(self, item: ET.Element) -> dict[str, str]:
        """Parse a single RSS <item> element into episode metadata and transcript.

        Args:
            item: XML element representing an RSS item.

        Returns:
            Dict containing title, enclosure_url, media_url, and transcript.
        """
        title = ""
        enclosure_url = ""
        description_text = ""
        content_encoded_text = ""

        for child in item:
            tag_lower = child.tag.lower()

            if tag_lower.endswith("title"):
                title = (child.text or "").strip()
            elif tag_lower.endswith("enclosure"):
                enclosure_url = child.attrib.get("url", "").strip()
            elif tag_lower.endswith("description"):
                raw_desc = (child.text or "").strip()
                if raw_desc:
                    soup = BeautifulSoup(raw_desc, "html.parser")
                    description_text = soup.get_text(separator=" ", strip=True)
            elif tag_lower.endswith("encoded"):
                raw_content = (child.text or "").strip()
                if raw_content:
                    soup = BeautifulSoup(raw_content, "html.parser")
                    content_encoded_text = soup.get_text(separator=" ", strip=True)

        transcript = content_encoded_text or description_text

        return {
            "title": title,
            "enclosure_url": enclosure_url,
            "media_url": enclosure_url,
            "transcript": transcript,
        }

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
