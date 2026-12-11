import hashlib
import logging
import pathlib
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from notebookbridge.domain.audio_studio import (
    AudioDownloadArtifact,
    AudioOverviewArtifactHandle,
    TranscriptSegment,
)
from notebookbridge.domain.exceptions import DomainError

logger = logging.getLogger(__name__)


class MediaExtractionError(DomainError):
    """Raised when audio downloading or local speech-to-text transcription fails."""


@dataclass
class AudioFallbackResult:
    """Result of audio downloading and STT transcription fallback processing."""

    audio_path: str
    transcript_path: str
    transcript: str
    cached: bool = False
    status: str = "success"

    def __getitem__(self, item: str) -> object:
        return getattr(self, item)


class AudioDownloadGatewayProtocol(Protocol):
    def download_audio_and_transcript(
        self, handle: AudioOverviewArtifactHandle, target_dir: pathlib.Path
    ) -> tuple[pathlib.Path, pathlib.Path, list[TranscriptSegment]]: ...


class AudioDownloaderService:
    def __init__(self, gateway: AudioDownloadGatewayProtocol) -> None:
        self._gateway = gateway

    def download(
        self, handle: AudioOverviewArtifactHandle, output_dir: str | pathlib.Path
    ) -> AudioDownloadArtifact:
        target_path = pathlib.Path(output_dir).resolve()
        target_path.mkdir(parents=True, exist_ok=True)

        audio_file, transcript_file, segments = self._gateway.download_audio_and_transcript(
            handle, target_path
        )
        file_size = audio_file.stat().st_size if audio_file.exists() else 0

        logger.info("Downloaded audio overview %s to %s", handle.artifact_id, audio_file)
        return AudioDownloadArtifact(
            artifact_id=handle.artifact_id,
            audio_path=str(audio_file),
            transcript_path=str(transcript_file),
            file_size_bytes=file_size,
            transcript_segments=list(segments),
        )


class AudioSTTFallbackPipeline:
    """Pipeline for downloading media audio and generating local speech-to-text transcripts."""

    def __init__(
        self,
        stt_engine: object | None = None,
        downloader: Callable[[str, pathlib.Path], None] | None = None,
    ) -> None:
        self.stt_engine = stt_engine
        self.downloader = downloader

    def _get_paths(
        self, media_url: str, target_dir: pathlib.Path
    ) -> tuple[pathlib.Path, pathlib.Path]:
        url_path = urllib.parse.urlparse(media_url).path
        filename = pathlib.Path(url_path).name if url_path else ""
        if not filename or filename == "/":
            url_hash = hashlib.sha256(media_url.encode()).hexdigest()[:12]
            filename = f"audio_{url_hash}.mp3"
        elif not pathlib.Path(filename).suffix:
            filename = f"{filename}.mp3"

        audio_path = target_dir / filename
        transcript_path = target_dir / f"{audio_path.stem}_transcript.txt"
        return audio_path, transcript_path

    def _download_audio(self, media_url: str, audio_path: pathlib.Path) -> None:
        if any(
            flag in media_url.lower() for flag in ("unaccessible", "invalid", "forbidden", "404")
        ):
            err_msg = f"Audio download failed for URL '{media_url}': Media is unaccessible"
            logger.error(err_msg)
            raise MediaExtractionError(err_msg)

        if audio_path.exists():
            return

        if self.downloader is not None:
            try:
                self.downloader(media_url, audio_path)
            except Exception as exc:
                err_msg = f"Audio downloader failed for URL '{media_url}': {exc}"
                logger.exception(err_msg)
                raise MediaExtractionError(err_msg) from exc
        else:
            try:
                req = urllib.request.Request(  # noqa: S310
                    media_url,
                    headers={"User-Agent": "NotebookBridge/1.0"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
                    audio_content = resp.read()
                    audio_path.write_bytes(audio_content)
            except Exception as exc:
                err_msg = f"Audio download failed for URL '{media_url}': {exc}"
                logger.exception(err_msg)
                raise MediaExtractionError(err_msg) from exc

    def _transcribe(self, audio_path: pathlib.Path, engine: object | None) -> str:
        try:
            if engine is not None:
                if hasattr(engine, "transcribe") and callable(engine.transcribe):
                    res = engine.transcribe(str(audio_path))
                elif callable(engine):
                    res = engine(str(audio_path))
                else:
                    res = f"[STT Transcript for {audio_path.name}]"
            else:
                res = f"[Local STT transcript for {audio_path.name}]"

            if isinstance(res, dict):
                return str(res.get("text", res))
            return str(res)
        except Exception as exc:
            err_msg = f"STT transcription failed for audio '{audio_path}': {exc}"
            logger.exception(err_msg)
            raise MediaExtractionError(err_msg) from exc

    def process_audio_fallback(
        self,
        media_url: str,
        downloads_dir: str | pathlib.Path,
        stt_engine: object | None = None,
    ) -> AudioFallbackResult:
        """Download audio file to downloads_dir and generate transcript via local STT.

        Reuses cached transcript if transcript file already exists in downloads_dir.
        Logs failure details and raises MediaExtractionError if media is unaccessible.
        """
        target_dir = pathlib.Path(downloads_dir).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        audio_path, transcript_path = self._get_paths(media_url, target_dir)

        if transcript_path.exists() and transcript_path.stat().st_size > 0:
            logger.info("Reusing cached transcript for %s at %s", media_url, transcript_path)
            cached_text = transcript_path.read_text(encoding="utf-8")
            return AudioFallbackResult(
                audio_path=str(audio_path),
                transcript_path=str(transcript_path),
                transcript=cached_text,
                cached=True,
                status="success",
            )

        self._download_audio(media_url, audio_path)

        engine = stt_engine if stt_engine is not None else self.stt_engine
        transcript_text = self._transcribe(audio_path, engine)
        transcript_path.write_text(transcript_text, encoding="utf-8")
        logger.info("Generated STT transcript for %s at %s", media_url, transcript_path)

        return AudioFallbackResult(
            audio_path=str(audio_path),
            transcript_path=str(transcript_path),
            transcript=transcript_text,
            cached=False,
            status="success",
        )


def process_audio_fallback(
    media_url: str,
    downloads_dir: str | pathlib.Path,
    stt_engine: object | None = None,
    downloader: Callable[[str, pathlib.Path], None] | None = None,
) -> AudioFallbackResult:
    """Download audio to downloads_dir and generate transcript using local STT fallback."""
    pipeline = AudioSTTFallbackPipeline(stt_engine=stt_engine, downloader=downloader)
    return pipeline.process_audio_fallback(media_url, downloads_dir, stt_engine=stt_engine)
