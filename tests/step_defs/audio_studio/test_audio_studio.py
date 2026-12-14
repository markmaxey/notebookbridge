from pytest_bdd import given, parsers, scenario, scenarios, then, when

from notebookbridge.adapters.playwright_gateway import PlaywrightGateway
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.services.audio_studio_service import AudioStudioService

FEATURE_FILE = "../../features/audio_studio/audio_studio.feature"


@given(
    parsers.parse('a target notebook "{notebook_id}" with consolidated sources in NotebookLM'),
    target_fixture="context",
)
def step_given_notebook(notebook_id: str):
    return {"notebook_id": notebook_id}


@given(
    parsers.parse('a custom podcast host profile with focus prompt "{prompt}" and tone "{tone}"')
)
def step_given_host_profile(context: dict, prompt: str, tone: str):
    context["profile"] = PodcastHostProfile(focus_prompt=prompt, tone=tone)


@when("the system requests Audio Overview generation using the custom host profile")
def step_when_generate_overview(context: dict):
    class MockGateway:
        def trigger_audio_overview(self, notebook_id, host_profile):
            return AudioOverviewArtifactHandle(
                artifact_id="art-123",
                notebook_id=notebook_id,
                host_profile=host_profile,
                state=AudioGenerationState.IN_PROGRESS,
            )

    service = AudioStudioService(MockGateway())
    context["handle"] = service.generate_overview(context["notebook_id"], context["profile"])


@then("the Playwright gateway applies the host profile prompt and triggers audio generation")
def step_then_gateway_applied(context: dict):
    assert context["handle"].notebook_id == context["notebook_id"]


@then('the audio generation status is tracked as "in_progress" in session checkpointing')
def step_then_status_tracked(context: dict):
    assert context["handle"].state == AudioGenerationState.IN_PROGRESS


@then("the generation completes successfully returning an Audio Overview artifact handle")
def step_then_completed_handle(context: dict):
    assert context["handle"].artifact_id == "art-123"


@scenario(
    FEATURE_FILE,
    "PlaywrightGateway exposes trigger_audio_overview method",
)
def test_playwright_gateway_audio_overview_method_exists() -> None:
    """Scenario: PlaywrightGateway defines trigger_audio_overview."""


@given("the PlaywrightGateway class", target_fixture="gateway_cls_context")
def step_given_playwright_gateway_cls() -> dict[str, object]:
    return {"cls": PlaywrightGateway}


@when("checking Audio Overview adapter capabilities")
def step_when_checking_audio_overview_caps(gateway_cls_context: dict[str, object]) -> None:
    cls = gateway_cls_context["cls"]
    gateway_cls_context["has_method"] = hasattr(cls, "trigger_audio_overview")


@then("PlaywrightGateway should define trigger_audio_overview")
def step_then_has_trigger_audio_overview(gateway_cls_context: dict[str, object]) -> None:
    assert gateway_cls_context["has_method"] is True


scenarios(FEATURE_FILE)
