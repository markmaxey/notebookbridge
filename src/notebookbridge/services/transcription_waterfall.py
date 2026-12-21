"""4-tier Google-preferred media transcription waterfall with JIT fallback notices."""

from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.gui.config import AppConfig
from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    FasterWhisperSTTEngine,
    MediaExtractionError,
)
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)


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
    transcription_tier: str = ""
    auto_generated_captions: bool = False
    fidelity_warnings: tuple[str, ...] = ()
    direct_url_passthrough: str = ""

    def __post_init__(self) -> None:
        if not self.transcription_tier:
            object.__setattr__(self, "transcription_tier", self.tier_used.value)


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
        audio_downloader: Callable[[str, Path], None] | None = None,
    ) -> None:
        self._config = config or AppConfig()
        self._auth_manager = auth_manager
        self._stt_engine = stt_engine
        self._extractor = transcript_extractor or MediaTranscriptExtractor()
        self._gemini_client = gemini_client
        self._notebooklm_passthrough = notebooklm_passthrough
        self._audio_downloader = audio_downloader

    def _try_native_captions(
        self,
        url: str,
        fetcher: Callable[[str], str] | None,
    ) -> tuple[str, bool, tuple[str, ...]]:
        if self._extractor.extract_youtube_id(url):
            meta = self._extractor.extract_youtube_transcript_with_metadata(url, fetcher=fetcher)
            raw = str(meta.get("transcript") or "")
            if raw and not raw.startswith("[Transcript unavailable"):
                raw_warnings = meta.get("fidelity_warnings") or []
                warnings = tuple(str(w) for w in raw_warnings if str(w).strip())
                return raw.strip(), bool(meta.get("auto_generated_captions")), warnings
        vimeo_host = (urlparse(url).hostname or "").lower().rstrip(".")
        if (vimeo_host == "vimeo.com" or vimeo_host.endswith(".vimeo.com")) and fetcher is not None:
            body = fetcher(url)
            if body and body.lstrip().startswith("WEBVTT"):
                parsed = self._extractor._parse_vtt(body)  # noqa: SLF001
                if parsed:
                    return parsed.strip(), False, ()
        return "", False, ()

    def _try_gemini_api(self, url: str) -> str:
        api_key = (self._config.gemini_api_key or "").strip() or os.environ.get(
            "GEMINI_API_KEY", ""
        ).strip()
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

    def _build_result(  # noqa: PLR0913
        self,
        *,
        title: str,
        description: str,
        transcript: str,
        tier_used: TranscriptionTier,
        jit_fallback_notice: str = "",
        auto_generated_captions: bool = False,
        fidelity_warnings: tuple[str, ...] = (),
        direct_url_passthrough: str = "",
    ) -> TranscriptionWaterfallResult:
        return TranscriptionWaterfallResult(
            title=title,
            description=description,
            transcript=transcript,
            tier_used=tier_used,
            jit_fallback_notice=jit_fallback_notice,
            markdown_body=format_media_markdown(description, transcript),
            transcription_tier=tier_used.value,
            auto_generated_captions=auto_generated_captions,
            fidelity_warnings=fidelity_warnings,
            direct_url_passthrough=direct_url_passthrough,
        )

    def _transcribe_local_whisper(self, url: str, engine: FasterWhisperSTTEngine) -> str:
        is_local = False
        if not url.lower().startswith(("http://", "https://")):
            try:
                is_local = Path(url).is_file()
            except (OSError, ValueError):
                is_local = False
        if is_local:
            return engine.transcribe(url)
        with tempfile.TemporaryDirectory() as tmp_dir:
            audio_path = Path(tmp_dir) / "media_audio.mp3"
            if self._audio_downloader is not None:
                try:
                    self._audio_downloader(url, audio_path)
                except MediaExtractionError:
                    raise
                except Exception as exc:
                    msg = f"Audio download failed for URL '{url}': {exc}"
                    raise MediaExtractionError(msg) from exc
            else:
                AudioSTTFallbackPipeline()._download_audio(url, audio_path)  # noqa: SLF001
            return engine.transcribe(str(audio_path))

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
        url = url.strip()
        try:
            native_text, auto_gen, native_warnings = self._try_native_captions(url, fetcher)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tier 1 (NATIVE_CAPTIONS) failed, falling through: %s", exc)
            native_text, auto_gen, native_warnings = "", False, ()
        if native_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=native_text,
                tier_used=TranscriptionTier.NATIVE_CAPTIONS,
                auto_generated_captions=auto_gen,
                fidelity_warnings=native_warnings,
                direct_url_passthrough=url,
            )

        try:
            gemini_text = self._try_gemini_api(url)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tier 2 (GEMINI_API) failed, falling through: %s", exc)
            gemini_text = ""
        if gemini_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=gemini_text,
                tier_used=TranscriptionTier.GEMINI_API,
                direct_url_passthrough=url,
            )

        try:
            notebooklm_text = self._try_jit_notebooklm(url, allow_jit_auth=allow_jit_auth)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tier 3 (JIT_NOTEBOOKLM) failed, falling through: %s", exc)
            notebooklm_text = ""
        if notebooklm_text:
            return self._build_result(
                title=title,
                description=description,
                transcript=notebooklm_text,
                tier_used=TranscriptionTier.JIT_NOTEBOOKLM,
                direct_url_passthrough=url,
            )

        engine = self._stt_engine or FasterWhisperSTTEngine(
            model_size=self._config.whisper_model_size
        )
        if engine.is_available():
            local_text = self._transcribe_local_whisper(url, engine)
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
                    fidelity_warnings=(notice,),
                    direct_url_passthrough=url,
                )
            msg = (
                "Unable to transcribe media: no native captions found, Google sign-in was skipped, "
                "and local faster-whisper returned an empty transcript."
            )
            raise MediaExtractionError(msg)

        msg = (
            "Unable to transcribe media: no native captions found, Google sign-in was skipped, "
            "and the optional 'faster-whisper' package is not installed. "
            "Click 'Sign in to Google' or run `uv sync --extra stt`."
        )
        raise MediaExtractionError(msg)
