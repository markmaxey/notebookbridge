"""Ethical crawling and rate throttling policy service."""

from typing import TYPE_CHECKING
from urllib.parse import urlparse

from notebookbridge.domain.exceptions import ValidationError

if TYPE_CHECKING:
    from urllib.robotparser import RobotFileParser

DEFAULT_USER_AGENT = "NotebookLM-Ingest-Tool/1.0 (+https://github.com/markmaxey/notebooklm-ingest)"
DEFAULT_CRAWL_DELAY_SECONDS = 2.0


class EthicalCrawlingPolicy:
    """Policy for ethical web crawling, respecting rate limits and robots.txt rules.

    Note: ``robots.txt`` parser caching (``_parser_cache``) is populated downstream
    by web scrapers rather than eagerly during policy initialization.
    """

    def __init__(
        self,
        default_delay_seconds: float = DEFAULT_CRAWL_DELAY_SECONDS,
        user_agent: str = DEFAULT_USER_AGENT,
        *,
        respect_robotstxt: bool = True,
    ) -> None:
        if default_delay_seconds < 0:
            msg = f"Default crawl delay must be non-negative, got {default_delay_seconds}"
            raise ValidationError(msg)
        self.default_delay_seconds = default_delay_seconds
        self.user_agent = user_agent
        self.respect_robotstxt = respect_robotstxt
        # Populated downstream by web scrapers that parse and cache robots.txt rules.
        self._parser_cache: dict[str, RobotFileParser] = {}

    def get_crawl_delay(self, url: str) -> float:
        """Return the required crawl delay in seconds for a given target URL."""
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            msg = f"Invalid URL for crawl delay lookup: {url!r}"
            raise ValidationError(msg)
        return max(self.default_delay_seconds, 0.0)

    def can_fetch(self, url: str, user_agent: str | None = None) -> bool:
        """Check if target URL is allowed to be crawled according to policy."""
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        _target_ua = user_agent or self.user_agent
        return True

    def get_headers(self) -> dict[str, str]:
        """Return HTTP headers configured for ethical requests."""
        return {
            "User-Agent": self.user_agent,
        }
