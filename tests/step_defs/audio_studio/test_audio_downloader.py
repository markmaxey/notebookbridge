import pathlib

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.services.audio_downloader import AudioDownloaderService

scenarios("../../features/audio_studio/audio_downloader.feature")


@given(
    parsers.parse('a completed Audio Overview artifact handle for notebook "{notebook_id}"'),
    target_fixture="context",
)
def step_given_completed_handle(notebook_id: str):
    handle = AudioOverviewArtifactHandle(
        artifact_id="art-999",
        notebook_id=notebook_id,
        host_profile=PodcastHostProfile(focus_prompt="Summary"),
        state=AudioGenerationState.COMPLETED,
        audio_url="https://notebooklm.google.com/audio/art-999.mp3",
    )
    return {"handle": handle}


@when(
    parsers.parse(
        'the system requests audio asset and transcript download to target directory "{target_dir}"'
    )
)
def step_when_download_assets(context: dict, target_dir: str, tmp_path: pathlib.Path):
    out_dir = tmp_path / target_dir

    class MockGateway:
        def download_audio_and_transcript(self, handle, target_dir):
            audio_p = target_dir / f"{handle.artifact_id}.mp3"
            transcript_p = target_dir / f"{handle.artifact_id}_transcript.json"
            audio_p.write_bytes(b"MOCK_AUDIO_DATA")
            transcript_p.write_text('{"segments": []}')
            return audio_p, transcript_p, [TranscriptSegment("Host 1", 0.0, 5.0, "Hello")]

    service = AudioDownloaderService(MockGateway())
    context["result"] = service.download(context["handle"], out_dir)


@then(parsers.parse('the audio file is saved atomically with extension "{ext}"'))
def step_then_audio_saved(context: dict, ext: str):
    assert context["result"].audio_path.endswith(ext)
    assert pathlib.Path(context["result"].audio_path).exists()


@then("the synchronized transcript is saved as a structured JSON transcript file")
def step_then_transcript_saved(context: dict):
    assert context["result"].transcript_path.endswith(".json")
    assert pathlib.Path(context["result"].transcript_path).exists()


@then("the download result returns paths to both audio and transcript local files")
def step_then_download_result_paths(context: dict):
    assert context["result"].file_size_bytes > 0
    assert len(context["result"].transcript_segments) == 1
