from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class AudioGenerationState(StrEnum):
    IDLE = "idle"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class PodcastHostProfile:
    focus_prompt: str
    tone: str = "conversational"
    target_length_minutes: int | None = None
    language: str = "en"


@dataclass(frozen=True)
class AudioOverviewRequest:
    notebook_id: str
    host_profile: PodcastHostProfile
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class AudioOverviewArtifactHandle:
    artifact_id: str
    notebook_id: str
    host_profile: PodcastHostProfile
    state: AudioGenerationState
    audio_url: str | None = None
    generation_time_seconds: float = 0.0


@dataclass(frozen=True)
class TranscriptSegment:
    speaker: str
    start_time_seconds: float
    end_time_seconds: float
    text: str


@dataclass(frozen=True)
class AudioDownloadArtifact:
    artifact_id: str
    audio_path: str
    transcript_path: str
    file_size_bytes: int
    transcript_segments: list[TranscriptSegment] = field(default_factory=list)
