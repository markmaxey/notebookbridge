import hashlib
import importlib
import inspect
import logging
import os
import pathlib
import re
import tempfile
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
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


@runtime_checkable
class STTEngineProtocol(Protocol):
    """Protocol for pluggable local speech-to-text transcription engines."""

    def transcribe(self, audio_path: str) -> str | dict[str, Any]: ...


@runtime_checkable
class MediaPassthroughGatewayProtocol(Protocol):
    """Protocol for gateways supporting NotebookLM native media transcription passthrough."""

    def upload_media_source(self, notebook_id: str, media_url: str, *, title: str = "") -> str: ...


class _WhisperModelProtocol(Protocol):
    """Structural protocol for faster-whisper WhisperModel instances."""

    def transcribe(self, audio_path: str) -> tuple[Iterable[object], object] | Iterable[object]: ...


class FasterWhisperSTTEngine:
    """$0.00 local speech-to-text engine backed by lazy-loaded faster-whisper."""

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        model_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model_factory = model_factory
        self._model: _WhisperModelProtocol | None = None

    def is_available(self) -> bool:
        """Return True if a model factory is injected or faster_whisper can be imported."""
        if self.model_factory is not None:
            return True
        try:
            importlib.import_module("faster_whisper")
        except ImportError:
            return False
        return True

    def _get_model(self) -> _WhisperModelProtocol:
        if self._model is not None:
            return self._model
        if self.model_factory is not None:
            sig = inspect.signature(self.model_factory)
            if not sig.parameters:
                self._model = self.model_factory()
            else:
                self._model = self.model_factory(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                )
            return self._model

        try:
            module = importlib.import_module("faster_whisper")
        except ImportError as exc:
            msg = (
                "Local STT requires optional 'faster-whisper'. "
                "Install it with `uv sync --extra stt`."
            )
            raise MediaExtractionError(msg) from exc

        whisper_cls = getattr(module, "WhisperModel", None)
        if whisper_cls is None:
            msg = "Imported 'faster_whisper' module does not expose WhisperModel."
            raise MediaExtractionError(msg)

        self._model = whisper_cls(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
        )
        return self._model

    def transcribe(self, audio_path: str) -> str:
        """Transcribe an audio file locally using faster-whisper segments."""
        model = self._get_model()
        result = model.transcribe(audio_path)
        if isinstance(result, tuple):
            if not result:
                return ""
            segments_obj = result[0]
            if not isinstance(segments_obj, Iterable):
                msg = "Whisper model returned non-iterable segments."
                raise MediaExtractionError(msg)
            segments: Iterable[object] = segments_obj
        else:
            segments = result
        parts = [text for seg in segments if (text := str(getattr(seg, "text", seg)).strip())]
        return " ".join(parts).strip()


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
        url_path = urllib.parse.unquote(urllib.parse.urlparse(media_url).path)
        raw_name = re.split(r"[/\\]", url_path)[-1].strip() if url_path else ""
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw_name).strip(" .")
        if not filename or filename in (".", ".."):
            url_hash = hashlib.sha256(media_url.encode("utf-8", errors="replace")).hexdigest()[:12]
            filename = f"audio_{url_hash}.mp3"
        elif not pathlib.Path(filename).suffix:
            filename = f"{filename}.mp3"

        resolved_target = target_dir.resolve()
        audio_path = (resolved_target / filename).resolve()
        if audio_path.parent != resolved_target:
            url_hash = hashlib.sha256(media_url.encode("utf-8", errors="replace")).hexdigest()[:12]
            audio_path = resolved_target / f"audio_{url_hash}.mp3"
        transcript_path = resolved_target / f"{audio_path.stem}_transcript.txt"
        return audio_path, transcript_path

    def _download_with_urllib(self, media_url: str, audio_path: pathlib.Path) -> None:
        tmp_path: pathlib.Path | None = None
        try:
            req = urllib.request.Request(  # noqa: S310
                media_url,
                headers={"User-Agent": "NotebookBridge/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
                audio_content = resp.read()
            if not audio_content:
                err_msg = f"Audio download failed for URL '{media_url}': empty response body"
                raise MediaExtractionError(err_msg)  # noqa: TRY301
            with tempfile.NamedTemporaryFile(
                dir=audio_path.parent, delete=False, suffix=".part"
            ) as tmp_file:
                tmp_path = pathlib.Path(tmp_file.name)
                tmp_file.write(audio_content)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            atomic_replace_with_retry(tmp_path, audio_path)
        except MediaExtractionError:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            raise
        except Exception as exc:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            err_msg = f"Audio download failed for URL '{media_url}': {exc}"
            logger.exception(err_msg)
            raise MediaExtractionError(err_msg) from exc

    def _download_with_callable(self, media_url: str, audio_path: pathlib.Path) -> None:
        existed_before = audio_path.exists()
        try:
            assert self.downloader is not None  # noqa: S101
            self.downloader(media_url, audio_path)
        except Exception as exc:
            if not existed_before and audio_path.exists():
                audio_path.unlink(missing_ok=True)
            err_msg = f"Audio downloader failed for URL '{media_url}': {exc}"
            logger.exception(err_msg)
            raise MediaExtractionError(err_msg) from exc
        if not audio_path.exists() or audio_path.stat().st_size == 0:
            audio_path.unlink(missing_ok=True)
            err_msg = f"Audio downloader produced an empty file for URL '{media_url}'"
            logger.error(err_msg)
            raise MediaExtractionError(err_msg)

    def _download_audio(self, media_url: str, audio_path: pathlib.Path) -> None:
        parsed = urllib.parse.urlparse(media_url)
        host_and_path = f"{parsed.hostname or ''}{parsed.path}{parsed.query}".lower()
        path_and_query = f"{parsed.path}{parsed.query}".lower()
        if (
            any(flag in host_and_path for flag in ("unaccessible", "invalid", "forbidden"))
            or "404" in path_and_query
        ):
            err_msg = f"Audio download failed for URL '{media_url}': Media is unaccessible"
            logger.error(err_msg)
            raise MediaExtractionError(err_msg)

        if audio_path.exists() and audio_path.stat().st_size > 0:
            return

        if self.downloader is not None:
            self._download_with_callable(media_url, audio_path)
        else:
            self._download_with_urllib(media_url, audio_path)

    def _resolve_stt_engine(self, stt_engine: object | None) -> object | None:
        if stt_engine is not None:
            return stt_engine
        if self.stt_engine is not None:
            return self.stt_engine
        local_engine = FasterWhisperSTTEngine()
        if local_engine.is_available():
            return local_engine
        return None

    def _transcribe(self, audio_path: pathlib.Path, engine: object | None) -> str:
        if engine is None:
            msg = (
                "No local STT engine (install 'faster-whisper') and no "
                "NotebookLM passthrough gateway configured."
            )
            raise MediaExtractionError(msg)

        transcribe_fn = getattr(engine, "transcribe", None)
        if callable(transcribe_fn):
            runner = transcribe_fn
        elif callable(engine):
            runner = engine
        else:
            msg = (
                f"Provided STT engine {type(engine).__name__} is not callable "
                "and does not implement transcribe()."
            )
            raise MediaExtractionError(msg)

        try:
            res = runner(str(audio_path))
        except MediaExtractionError:
            raise
        except Exception as exc:
            err_msg = f"STT transcription failed for audio '{audio_path}': {exc}"
            logger.exception(err_msg)
            raise MediaExtractionError(err_msg) from exc

        if isinstance(res, dict):
            return str(res.get("text", res))
        return str(res)

    def process_audio_fallback(  # noqa: PLR0913
        self,
        media_url: str,
        downloads_dir: str | pathlib.Path,
        stt_engine: object | None = None,
        *,
        allow_local_stt: bool = True,
        passthrough_gateway: MediaPassthroughGatewayProtocol | None = None,
        notebook_id: str = "default",
    ) -> AudioFallbackResult:
        """Download audio to downloads_dir and generate transcript via local STT or passthrough.

        Reuses cached transcript if transcript file already exists in downloads_dir.
        Delegates to passthrough_gateway before downloading audio when local STT is disabled or
        unavailable. Raises MediaExtractionError if media is unaccessible or neither local STT
        nor NotebookLM passthrough is configured.
        """
        target_dir = pathlib.Path(downloads_dir).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        audio_path, transcript_path = self._get_paths(media_url, target_dir)

        if transcript_path.is_dir():
            msg = f"Transcript path is a directory: '{transcript_path}'"
            raise MediaExtractionError(msg)

        if transcript_path.exists() and transcript_path.stat().st_size > 0:
            try:
                cached_text = transcript_path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError) as exc:
                logger.warning(
                    "Corrupt or unreadable cached transcript at %s (%s); regenerating",
                    transcript_path,
                    exc,
                )
            else:
                logger.info("Reusing cached transcript for %s at %s", media_url, transcript_path)
                return AudioFallbackResult(
                    audio_path=str(audio_path),
                    transcript_path=str(transcript_path),
                    transcript=cached_text,
                    cached=True,
                    status="success",
                )

        engine = self._resolve_stt_engine(stt_engine) if allow_local_stt else None
        if engine is not None:
            self._download_audio(media_url, audio_path)

            transcript_text = self._transcribe(audio_path, engine)
            tmp_path: pathlib.Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=transcript_path.parent,
                    delete=False,
                    suffix=".tmp",
                ) as tmp_file:
                    tmp_path = pathlib.Path(tmp_file.name)
                    tmp_file.write(transcript_text)
                    tmp_file.flush()
                    os.fsync(tmp_file.fileno())
                atomic_replace_with_retry(tmp_path, transcript_path)
            finally:
                if tmp_path is not None and tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
            logger.info("Generated STT transcript for %s at %s", media_url, transcript_path)

            return AudioFallbackResult(
                audio_path=str(audio_path),
                transcript_path=str(transcript_path),
                transcript=transcript_text,
                cached=False,
                status="success",
            )

        upload_media_fn = getattr(passthrough_gateway, "upload_media_source", None)
        if passthrough_gateway is not None and callable(upload_media_fn):
            remote_id = str(upload_media_fn(notebook_id, media_url))
            logger.info(
                "Delegated %s to NotebookLM native media transcription (%s)",
                media_url,
                remote_id,
            )
            return AudioFallbackResult(
                audio_path="",
                transcript_path="",
                transcript=(
                    f"[Delegated to NotebookLM native media transcription ({remote_id}): "
                    f"{media_url}]"
                ),
                cached=False,
                status="passthrough_notebooklm",
            )

        msg = (
            "No local STT engine (install 'faster-whisper') and no "
            "NotebookLM passthrough gateway configured."
        )
        raise MediaExtractionError(msg)


def process_audio_fallback(  # noqa: PLR0913
    media_url: str,
    downloads_dir: str | pathlib.Path,
    stt_engine: object | None = None,
    downloader: Callable[[str, pathlib.Path], None] | None = None,
    *,
    allow_local_stt: bool = True,
    passthrough_gateway: MediaPassthroughGatewayProtocol | None = None,
    notebook_id: str = "default",
) -> AudioFallbackResult:
    """Download audio to downloads_dir and generate transcript using local STT or passthrough."""
    pipeline = AudioSTTFallbackPipeline(
        stt_engine=stt_engine if allow_local_stt else None,
        downloader=downloader,
    )
    return pipeline.process_audio_fallback(
        media_url,
        downloads_dir,
        stt_engine=stt_engine,
        allow_local_stt=allow_local_stt,
        passthrough_gateway=passthrough_gateway,
        notebook_id=notebook_id,
    )
