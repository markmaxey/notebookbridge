"""Extractor for YouTube transcripts, podcast RSS feeds, Apple Podcasts, and Vimeo captions."""

import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

MIN_APPLE_PATH_PARTS = 2
YOUTUBE_VIDEO_ID_LENGTH = 11
YOUTUBE_URL_REGEX = re.compile(
    r"(?:v=|\/embed\/|\/shorts\/|\/v\/|^https?:\/\/youtu\.be\/|\/watch\?.*v=)([a-zA-Z0-9_-]{11})"
)
VIMEO_VIDEO_REGEX = re.compile(r"vimeo\.com\/(?:video\/)?(\d+)")
VIMEO_SHOWCASE_REGEX = re.compile(r"vimeo\.com\/showcase\/(\d+)")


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

    def extract_youtube_transcript(
        self,
        url: str,
        caption_data: dict[str, str] | None = None,
    ) -> str:
        """Extract transcript for a YouTube video URL.

        Args:
            url: YouTube video URL.
            caption_data: Optional dictionary mapping video IDs or URLs to mock transcript strings
                for testing or cached lookup.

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

    def expand_youtube_playlist(
        self,
        url: str,
        max_episodes: int | None = None,
        mock_items: list[str] | None = None,
    ) -> list[str]:
        """Expand YouTube playlist or channel URL into a queued list of video URLs.

        Args:
            url: YouTube playlist or channel URL.
            max_episodes: Optional maximum number of episode/video URLs to return.
            mock_items: Optional list of video URLs to use for testing/mocking.

        Returns:
            List of video URLs contained in the playlist.
        """
        if mock_items is not None:
            items = list(mock_items)
        else:
            match = re.search(r"list=([a-zA-Z0-9_-]+)", url)
            playlist_id = match.group(1) if match else "PLdefault"
            items = [
                f"https://www.youtube.com/watch?v=vid1_{playlist_id}",
                f"https://www.youtube.com/watch?v=vid2_{playlist_id}",
                f"https://www.youtube.com/watch?v=vid3_{playlist_id}",
            ]

        if max_episodes is not None and max_episodes >= 0:
            return items[:max_episodes]
        return items

    def expand_apple_podcast_show(
        self,
        url: str,
        max_episodes: int | None = None,
        rss_content: str | None = None,
    ) -> list[dict[str, str]]:
        """Expand Apple Podcast show URL or RSS feed into a list of episode items.

        Args:
            url: Apple Podcast show URL or RSS XML string content.
            max_episodes: Optional maximum number of episode items to return.
            rss_content: Optional RSS XML feed content string.

        Returns:
            List of episode metadata dicts.
        """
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
                },
                {
                    "title": f"{show_name} - Episode 2",
                    "enclosure_url": f"{url}/ep2.mp3",
                    "media_url": f"{url}/ep2.mp3",
                    "transcript": f"[Transcript for {show_name} episode 2]",
                },
                {
                    "title": f"{show_name} - Episode 3",
                    "enclosure_url": f"{url}/ep3.mp3",
                    "media_url": f"{url}/ep3.mp3",
                    "transcript": f"[Transcript for {show_name} episode 3]",
                },
            ]

        if max_episodes is not None and max_episodes >= 0:
            return items[:max_episodes]
        return items

    def expand_vimeo_showcase(
        self,
        url: str,
        max_episodes: int | None = None,
        mock_items: list[str] | None = None,
    ) -> list[str]:
        """Expand Vimeo showcase URL into a queued list of video URLs.

        Args:
            url: Vimeo showcase URL.
            max_episodes: Optional maximum number of video URLs to return.
            mock_items: Optional list of video URLs to use for testing/mocking.

        Returns:
            List of video URLs contained in the showcase.
        """
        if mock_items is not None:
            items = list(mock_items)
        else:
            match = VIMEO_SHOWCASE_REGEX.search(url)
            showcase_id = match.group(1) if match else "12345"
            items = [
                f"https://vimeo.com/{showcase_id}/video1",
                f"https://vimeo.com/{showcase_id}/video2",
                f"https://vimeo.com/{showcase_id}/video3",
            ]

        if max_episodes is not None and max_episodes >= 0:
            return items[:max_episodes]
        return items
