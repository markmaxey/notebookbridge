import logging
from typing import Protocol

from notebookbridge.domain.audio_studio import (
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)

logger = logging.getLogger(__name__)


class AudioGatewayProtocol(Protocol):
    def trigger_audio_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle: ...


class AudioStudioService:
    def __init__(self, gateway: AudioGatewayProtocol) -> None:
        self._gateway = gateway

    def generate_overview(
        self, notebook_id: str, host_profile: PodcastHostProfile
    ) -> AudioOverviewArtifactHandle:
        if not notebook_id or not notebook_id.strip():
            msg = "notebook_id cannot be empty"
            raise ValueError(msg)
        if not host_profile.focus_prompt or not host_profile.focus_prompt.strip():
            msg = "focus_prompt cannot be empty"
            raise ValueError(msg)

        logger.info(
            "Triggering Audio Overview for notebook %s with custom host profile",
            notebook_id,
        )
        return self._gateway.trigger_audio_overview(notebook_id, host_profile)
