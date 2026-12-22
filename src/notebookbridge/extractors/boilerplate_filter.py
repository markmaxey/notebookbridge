"""Boilerplate filter for stripping web page navigation, ads, and layout noise."""

from bs4 import BeautifulSoup


class BoilerplateFilter:
    """Strips HTML clutter (navbars, footers, cookie banners, scripts) from raw text."""

    def __init__(self, noise_tags: list[str] | None = None) -> None:
        self.noise_tags = (
            list(noise_tags)
            if noise_tags is not None
            else [
                "nav",
                "footer",
                "header",
                "script",
                "style",
                "aside",
                "noscript",
                "svg",
                "math",
                "iframe",
                "object",
                "embed",
                "template",
            ]
        )

    def clean_html(self, raw_html: str, url: str | None = None) -> str:
        """Returns cleaned text from raw HTML payload."""
        _ = url
        if not raw_html or not raw_html.strip():
            return ""

        soup = BeautifulSoup(raw_html, "html.parser")

        # Strip explicit noise tags
        for tag in self.noise_tags:
            for match in soup.find_all(tag):
                match.decompose()

        def is_noise_class(c: str | list[str] | None) -> bool:
            if not c:
                return False
            class_str = " ".join(c) if isinstance(c, list) else str(c)
            class_lower = class_str.lower()
            if any(n in class_lower for n in ("cookie", "banner", "popup")):
                return True
            return any(token.startswith("ad-") for token in class_lower.split())

        # Strip common noise classes/ids
        for match in soup.find_all(class_=is_noise_class):
            match.decompose()

        # Extract text or fallback to body text
        main_content = soup.find("main") or soup.find("article") or soup.find("body") or soup
        return str(main_content.get_text(separator="\n", strip=True))
