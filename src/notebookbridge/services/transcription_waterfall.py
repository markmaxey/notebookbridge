"""4-tier Google-preferred media transcription waterfall with JIT fallback notices."""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.gui.config import AppConfig
from notebookbridge.services.audio_downloader import FasterWhisperSTTEngine, MediaExtractionError
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind

if TYPE_CHECKING:
    from collections.abc import Callable


class TranscriptionTier(StrEnum):
    """Ordered tiers in the Google-preferred media transcription waterfall."""

    NATIVE_CAPTIONS = "native_captions"
    GEMINI_API = "gemini_api"
    JIT_NOTEBOOKLM = "jit_notebooklm"
    LOCAL_FASTER_WHISPER = "local_faster_whisper"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class TranscriptionWaterfallResult:
    """Result returned by MediaTranscriptionWaterfall.transcribe()."""

    title: str
    description: str
    transcript: str
    tier_used: TranscriptionTier
    jit_fallback_notice: str = ""
    markdown_body: str = ""


def format_media_markdown(description: str, transcript: str) -> str:
    """Format unified ## Description and ## Transcript Markdown body."""
    desc_text = description.strip() or "No description provided."
    trans_text = transcript.strip()
    return f"## Description\n\n{desc_text}\n\n## Transcript\n\n{trans_text}"


class MediaTranscriptionWaterfall:
    """4-tier Google-preferred transcription waterfall for YouTube, Vimeo, and Podcasts.

    Tiers:
        1. NATIVE_CAPTIONS: Zero-key platform captions / RSS transcript.
        2. GEMINI_API: Optional user-configured Gemini API key.
        3. JIT_NOTEBOOKLM: Authenticated or 1-click JIT Google NotebookLM passthrough.
        4. LOCAL_FASTER_WHISPER: Local $0.00 faster-whisper STT with explicit JIT fallback notice.
        5. UNAVAILABLE: Raises MediaExtractionError with actionable recovery guidance.
    """

    def __init__(  # noqa: PLR0913
        self,
        config: AppConfig | None = None,
        auth_manager: AuthSessionManager | None = None,
        stt_engine: FasterWhisperSTTEngine | None = None,
        transcript_extractor: MediaTranscriptExtractor | None = None,
        gemini_client: Callable[[str, str], str] | None = None,
        notebooklm_passthrough: Callable[[str], str] | None = None,
    ) -> None:
        self._config = config or AppConfig()
        self._auth_manager = auth_manager
        self._stt_engine = stt_engine
        self._extractor = transcript_extractor or MediaTranscriptExtractor()
        self._gemini_client = gemini_client
        self._notebooklm_passthrough = notebooklm_passthrough

    def _try_native_captions(
        self,
        url: str,
        fetcher: Callable[[str], str] | None,
    ) -> str:
        if self._extractor.extract_youtube_id(url):
            raw = self._extractor.extract_youtube_transcript(url, fetcher=fetcher)
            if raw and not raw.startswith("[Transcript unavailable"):
                return raw.strip()
        if "vimeo.com" in url.lower() and fetcher is not None:
            body = fetcher(url)
            if body.lstrip().startswith("WEBVTT"):
                parsed = self._extractor._parse_vtt(body)  # noqa: SLF001
                if parsed:
                    return parsed.strip()
        return ""

    def _try_gemini_api(self, url: str) -> str:
        api_key = (self._config.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
        if not api_key or self._gemini_client is None:
            return ""
        result = self._gemini_client(url, api_key)
        return result.strip() if result else ""

    def _is_notebooklm_connected(self, *, allow_jit_auth: bool) -> bool:
        if self._auth_manager is None:
            return False
        status = self._auth_manager.get_status(ProviderKind.NOTEBOOKLM)
        connected = status.status == "connected"
        if not connected and allow_jit_auth:
            auth_status = self._auth_manager.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)
            connected = getattr(auth_status, "status", "") == "connected"
        return connected

    def _try_jit_notebooklm(self, url: str, *, allow_jit_auth: bool) -> str:
        if self._notebooklm_passthrough is None:
            return ""
        if not self._is_notebooklm_connected(allow_jit_auth=allow_jit_auth):
            return ""
        result = self._notebooklm_passthrough(url)
        return result.strip() if result else ""

    def _build_result(
        self,
        *,
        title: str,
        description: str,
        transcript: str,
        tier_used: TranscriptionTier,
        jit_fallback_notice: str = "",
    ) -> TranscriptionWaterfallResult:
        return TranscriptionWaterfallResult(
            title=title,
            description=description,
            transcript=transcript,
            tier_used=tier_used,
            jit_fallback_notice=jit_fallback_notice,
            markdown_body=format_media_markdown(description, transcript),
        )

    def transcribe(
        self,
        url: str,
        *,
        title: str = "",
        description: str = "",
        allow_jit_auth: bool = True,
        fetcher: Callable[[str], str] | None = None,
    ) -> TranscriptionWaterfallResult:
        """Execute the 4-tier Google-preferred transcription waterfall for a media URL."""
        native_text = self._try_native_captions(url, fetcher)
        if native_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=native_text,
                tier_used=TranscriptionTier.NATIVE_CAPTIONS,
            )

        gemini_text = self._try_gemini_api(url)
        if gemini_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=gemini_text,
                tier_used=TranscriptionTier.GEMINI_API,
            )

        notebooklm_text = self._try_jit_notebooklm(url, allow_jit_auth=allow_jit_auth)
        if notebooklm_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=notebooklm_text,
                tier_used=TranscriptionTier.JIT_NOTEBOOKLM,
            )

        engine = self._stt_engine or FasterWhisperSTTEngine(
            model_size=self._config.whisper_model_size
        )
        if engine.is_available():
            local_text = engine.transcribe(url)
            if local_text and local_text.strip():
                notice = (
                    f"Using local faster-whisper ({engine.model_size}) because Google sign-in "
                    "was skipped; accuracy may be lower than Google transcription."
                )
                return self._build_result(
                    title=title,
                    description=description,
                    transcript=local_text.strip(),
                    tier_used=TranscriptionTier.LOCAL_FASTER_WHISPER,
                    jit_fallback_notice=notice,
                )

        msg = (
            "Unable to transcribe media: no native captions found, Google sign-in was skipped, "
            "and the optional 'faster-whisper' package is not installed. "
            "Click 'Sign in to Google' or run `uv sync --extra stt`."
        )
        raise MediaExtractionError(msg)
