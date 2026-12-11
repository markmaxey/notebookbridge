"""NotebookBridge Virality Share Engine."""

import base64
import json
import urllib.parse
from typing import Any


class ViralityShareEngine:
    """Engine for generating and decoding share links and social share snippets."""

    def generate_share_link(
        self,
        preset_name: str,
        config: dict[str, Any],
        base_url: str = "https://notebookbridge.com/share",
    ) -> str:
        """Generate a share link containing encoded preset configuration."""
        payload = dict(config)
        if "name" not in payload:
            payload["name"] = preset_name
        json_str = json.dumps(payload)
        b64_str = base64.urlsafe_b64encode(json_str.encode("utf-8")).decode("utf-8").rstrip("=")

        delimiter = "&" if "?" in base_url else "?"
        return f"{base_url}{delimiter}data={b64_str}"

    def decode_share_link(self, share_url: str) -> dict[str, Any]:
        """Decode and validate a shared preset configuration link."""
        parsed = urllib.parse.urlparse(share_url)
        query_params = urllib.parse.parse_qs(parsed.query)

        if "data" not in query_params or not query_params["data"]:
            msg = f"Invalid share URL: missing 'data' query parameter in '{share_url}'"
            raise ValueError(msg)

        data_str = query_params["data"][0]
        padding_needed = (4 - len(data_str) % 4) % 4
        data_str += "=" * padding_needed

        try:
            decoded_bytes = base64.urlsafe_b64decode(data_str.encode("utf-8"))
            config = json.loads(decoded_bytes.decode("utf-8"))
        except Exception as err:
            msg = f"Failed to decode share link data: {err}"
            raise ValueError(msg) from err

        if not isinstance(config, dict):
            msg = "Decoded share link payload is not a JSON object"
            raise TypeError(msg)

        return config

    def generate_social_share_snippet(self, preset_name: str, share_url: str) -> dict[str, str]:
        """Generate formatted social share snippets (markdown, html, tweet, badge)."""
        badge_url = "https://img.shields.io/badge/Powered%20by-NotebookBridge-blue"
        tweet_text = (
            f"Check out my '{preset_name}' preset for NotebookBridge! "
            f"{share_url} #NotebookBridge #AI"
        )
        return {
            "markdown": f"[Try '{preset_name}' on NotebookBridge]({share_url})",
            "html": f'<a href="{share_url}">Try {preset_name} on NotebookBridge</a>',
            "tweet": tweet_text,
            "badge": f"[![Powered by NotebookBridge]({badge_url})]({share_url})",
        }
