import logging
import pathlib
from typing import Protocol

from notebookbridge.domain.audio_studio import (
    AudioDownloadArtifact,
    AudioOverviewArtifactHandle,
    TranscriptSegment,
)

logger = logging.getLogger(__name__)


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
