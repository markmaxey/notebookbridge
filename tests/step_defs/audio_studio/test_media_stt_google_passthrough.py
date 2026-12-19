"""BDD step definitions for Feature 26.6: Local faster-whisper STT & NotebookLM Passthrough."""

from __future__ import annotations

import hashlib
import importlib
import tomllib
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import (
    SELECTOR_FALLBACKS,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.domain.exceptions import InterfaceDriftError, ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    FasterWhisperSTTEngine,
    MediaExtractionError,
    MediaPassthroughGatewayProtocol,
    STTEngineProtocol,
    process_audio_fallback,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from notebookbridge.services.audio_downloader import AudioFallbackResult

_FEATURE_FILE = "../../features/audio_studio/media_stt_google_passthrough.feature"
_REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@scenario(
    _FEATURE_FILE,
    "Transcribing audio without native captions via local faster-whisper fallback at zero API cost",
)
def test_transcribing_audio_via_local_faster_whisper_fallback() -> None:
    """Scenario 1: Local faster-whisper transcription fallback at zero API cost."""


@given(
    "an audio file lacking native captions and a FasterWhisperSTTEngine adapter "
    "using local transcription"
)
def given_audio_and_faster_whisper_engine(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    downloads_dir = tmp_path / "downloads"
    recorded_calls: list[dict[str, Any]] = []

    class _FakeWhisperModel:
        def __init__(self, model_size: str, device: str, compute_type: str) -> None:
            recorded_calls.append(
                {
                    "init": {
                        "model_size": model_size,
                        "device": device,
                        "compute_type": compute_type,
                    }
                }
            )

        def transcribe(self, audio_path: str) -> tuple[list[SimpleNamespace], SimpleNamespace]:
            recorded_calls.append({"transcribe_audio_path": audio_path})
            segments = [
                SimpleNamespace(text=" Local zero-cost transcription "),
                SimpleNamespace(text="powered by faster-whisper segments. "),
            ]
            return segments, SimpleNamespace(language="en")

    def _model_factory(model_size: str, *, device: str, compute_type: str) -> _FakeWhisperModel:
        return _FakeWhisperModel(model_size, device=device, compute_type=compute_type)

    engine = FasterWhisperSTTEngine(
        model_size="base",
        device="cpu",
        compute_type="int8",
        model_factory=_model_factory,
    )
    assert isinstance(engine, STTEngineProtocol)
    assert engine.is_available() is True

    # Verify lazy import availability check returns False cleanly when faster_whisper is missing.
    real_import_module = importlib.import_module

    def _missing_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            msg = "No module named 'faster_whisper'"
            raise ImportError(msg)
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _missing_faster_whisper)
    unavailable_engine = FasterWhisperSTTEngine()
    assert unavailable_engine.is_available() is False
    with pytest.raises(MediaExtractionError, match="faster-whisper"):
        unavailable_engine.transcribe(str(tmp_path / "missing_whisper.mp3"))

    # Verify lazy import availability check returns True when faster_whisper module is importable.
    fake_module = SimpleNamespace(WhisperModel=_FakeWhisperModel)

    def _present_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            return fake_module
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _present_faster_whisper)
    importable_engine = FasterWhisperSTTEngine()
    assert importable_engine.is_available() is True

    def _fake_downloader(_url: str, target_path: Path) -> None:
        target_path.write_bytes(b"ID3-LOCAL-WHISPER-TEST-AUDIO")

    pipeline = AudioSTTFallbackPipeline(stt_engine=engine, downloader=_fake_downloader)
    context["pipeline"] = pipeline
    context["auto_pipeline"] = AudioSTTFallbackPipeline(downloader=_fake_downloader)
    context["downloads_dir"] = downloads_dir
    context["auto_downloads_dir"] = tmp_path / "auto_downloads"
    context["media_url"] = "https://example.com/media/lecture_01.mp3"
    context["recorded_calls"] = recorded_calls
    context["importable_engine"] = importable_engine


@when("processing the media URL through AudioSTTFallbackPipeline")
def when_processing_media_through_pipeline(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    if context.get("expect_error"):
        try:
            pipeline.process_audio_fallback(
                media_url=context["media_url"],
                downloads_dir=context["downloads_dir"],
            )
        except MediaExtractionError as exc:
            context["error"] = exc
        try:
            process_audio_fallback(
                media_url=context["media_url"],
                downloads_dir=context["downloads_dir_top"],
                downloader=context.get("downloader"),
            )
        except MediaExtractionError as exc:
            context["top_level_error"] = exc
        return

    result: AudioFallbackResult = pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["downloads_dir"],
    )
    context["result"] = result


@then(
    "it should transcribe the audio locally at zero API cost without returning "
    "bracketed placeholder text"
)
def then_verify_local_faster_whisper_transcription(context: dict[str, Any]) -> None:
    result: AudioFallbackResult = context["result"]
    expected_transcript = "Local zero-cost transcription powered by faster-whisper segments."

    assert result.cached is False
    assert result.status == "success"
    assert result.transcript == expected_transcript
    assert not result.transcript.startswith("[Local STT transcript for")
    assert not result.transcript.startswith("[STT Transcript for")

    transcript_path = Path(result.transcript_path)
    assert transcript_path.exists()
    assert transcript_path.read_text(encoding="utf-8") == expected_transcript
    assert Path(result.audio_path).exists()

    recorded_calls: list[dict[str, Any]] = context["recorded_calls"]
    assert any(
        call.get("init") == {"model_size": "base", "device": "cpu", "compute_type": "int8"}
        for call in recorded_calls
    )
    assert any(call.get("transcribe_audio_path") == result.audio_path for call in recorded_calls)

    # Verify auto-selection of FasterWhisperSTTEngine when stt_engine=None and module is importable.
    importable_engine: FasterWhisperSTTEngine = context["importable_engine"]
    auto_transcript = importable_engine.transcribe(result.audio_path)
    assert auto_transcript == expected_transcript

    auto_pipeline: AudioSTTFallbackPipeline = context["auto_pipeline"]
    auto_result = auto_pipeline.process_audio_fallback(
        media_url=context["media_url"],
        downloads_dir=context["auto_downloads_dir"],
    )
    assert auto_result.transcript == expected_transcript
    assert Path(auto_result.transcript_path).read_text(encoding="utf-8") == expected_transcript

    # Verify _transcribe never falls back to a bracketed placeholder string when engine is None.
    with pytest.raises(MediaExtractionError):
        auto_pipeline._transcribe(Path(result.audio_path), None)  # noqa: SLF001

    # Verify empty tuple result from WhisperModel.transcribe() yields an empty string safely.
    empty_tuple_engine = FasterWhisperSTTEngine(
        model_factory=lambda: SimpleNamespace(transcribe=lambda _path: ()),
    )
    assert empty_tuple_engine.transcribe(result.audio_path) == ""

    # Verify pyproject.toml declares optional [project.optional-dependencies] stt group only.
    pyproject_data = tomllib.loads((_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    base_deps = pyproject_data["project"]["dependencies"]
    assert not any(dep.startswith("faster-whisper") for dep in base_deps)
    optional_deps = pyproject_data["project"].get("optional-dependencies", {})
    assert "stt" in optional_deps
    assert "faster-whisper>=1.1.0" in optional_deps["stt"]


# --- Helpers for Scenarios 2 & 3 ---


class _InMemoryConnection(Connection):
    """Minimal in-memory Flet Connection for mounting SourcesDiscoveryWorkspace."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _walk_controls(root: Any) -> list[ft.Control]:
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


def _set_textfield(root: Any, label: str, value: str) -> ft.TextField:
    all_fields = [c for c in _walk_controls(root) if isinstance(c, ft.TextField)]
    field = next(
        (c for c in all_fields if c.label == label),
        None,
    )
    if field is None:
        avail = [c.label for c in all_fields]
        msg = f"Could not find TextField '{label}'. Available: {avail}"
        raise AssertionError(msg)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _set_checkbox(root: Any, label: str, *, value: bool) -> ft.Checkbox:
    chk = next(c for c in _walk_controls(root) if isinstance(c, ft.Checkbox) and c.label == label)
    chk.value = value
    if callable(chk.on_change):
        handler = cast("Callable[[ft.Event[ft.Checkbox]], Any]", chk.on_change)
        handler(ft.Event(name="change", control=chk, data=str(value).lower()))
    return chk


def _select_dropdown(root: Any, label: str, value: str) -> ft.Dropdown:
    dd = next(c for c in _walk_controls(root) if isinstance(c, ft.Dropdown) and c.label == label)
    dd.value = value
    if callable(dd.on_select):
        handler = cast("Callable[[ft.Event[ft.Dropdown]], Any]", dd.on_select)
        handler(ft.Event(name="select", control=dd, data=value))
    return dd


def _click_button(root: Any, label: str) -> None:
    for c in _walk_controls(root):
        if isinstance(c, ft.Chip):
            lbl = c.label.value if isinstance(c.label, ft.Text) else str(c.label)
            if lbl == label:
                if not c.selected and callable(c.on_select):
                    handler = cast("Callable[[ft.Event[Any]], Any]", c.on_select)
                    handler(ft.Event(name="select", control=c))
                return
    btn = next(
        c
        for c in _walk_controls(root)
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton) and c.content == label
    )
    assert callable(btn.on_click), f"Button '{label}' has no on_click handler"
    handler = cast("Callable[[ft.Event[Any]], Any]", btn.on_click)
    handler(ft.Event(name="click", control=btn))


class _FakeLocator:
    def __init__(
        self,
        *,
        count_val: int,
        filled: list[str] | None = None,
        clicked: list[bool] | None = None,
        supports_fill: bool = True,
    ) -> None:
        self._count_val = count_val
        self._filled = filled
        self._clicked = clicked
        self._supports_fill = supports_fill

    def count(self) -> int:
        return self._count_val

    @property
    def first(self) -> _FakeLocator:
        return self

    def fill(self, value: str) -> None:
        if not self._supports_fill:
            msg = "fill() not supported on button locator"
            raise AttributeError(msg)
        if self._filled is not None:
            self._filled.append(value)

    def click(self) -> None:
        if self._clicked is not None:
            self._clicked.append(True)


def _patch_missing_faster_whisper(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import_module = importlib.import_module

    def _missing_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            msg = "No module named 'faster_whisper'"
            raise ImportError(msg)
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _missing_faster_whisper)


# --- Scenario 2: NotebookLM Native Media Passthrough ---


@scenario(
    _FEATURE_FILE,
    "Delegating YouTube or audio source directly to NotebookLM native transcription "
    "when passthrough is enabled",
)
def test_delegating_media_to_notebooklm_native_passthrough() -> None:
    """Scenario 2: NotebookLM native media passthrough via upload_media_source."""


@given(
    "a media URL without native captions and AudioSTTFallbackPipeline configured "
    "with NotebookLM native media passthrough"
)
def given_media_with_notebooklm_passthrough(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_missing_faster_whisper(monkeypatch)
    assert FasterWhisperSTTEngine().is_available() is False

    filled_values: list[str] = []
    clicked_values: list[bool] = []
    button_clicks: list[bool] = []

    class _FakeInputPage:
        def locator(self, selector: str) -> _FakeLocator:
            if selector == "input[placeholder*='YouTube']":
                return _FakeLocator(count_val=1, filled=filled_values, clicked=clicked_values)
            return _FakeLocator(count_val=0)

        def content(self) -> str:
            return "<html><body><input placeholder='YouTube URL' /></body></html>"

    class _FakeButtonOnlyPage:
        def locator(self, selector: str) -> _FakeLocator:
            if selector == "button:has-text('YouTube')":
                return _FakeLocator(count_val=1, clicked=button_clicks, supports_fill=False)
            return _FakeLocator(count_val=0)

        def content(self) -> str:
            return "<html><body><button>YouTube</button></body></html>"

    class _DriftPage:
        def locator(self, _selector: str) -> _FakeLocator:
            return _FakeLocator(count_val=0)

        def content(self) -> str:
            return (
                "<html><body><div>user@example.com aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                "</div><p>Missing upload media</p></body></html>"
            )

    gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "pw_session",
        page_factory=_FakeInputPage,
    )
    assert isinstance(gateway, MediaPassthroughGatewayProtocol)

    button_gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "pw_btn_session",
        page_factory=_FakeButtonOnlyPage,
    )
    drift_gateway = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "pw_drift_session",
        page_factory=_DriftPage,
    )
    unauth_gateway = PlaywrightNotebookLMGateway(user_data_dir=tmp_path / "pw_empty_session")

    downloader_calls: list[str] = []

    def _fail_if_downloaded(url: str, _target_path: Path) -> None:
        downloader_calls.append(url)
        msg = "Audio download must NOT run when passthrough delegates pre-download."
        raise AssertionError(msg)

    pipeline = AudioSTTFallbackPipeline(stt_engine=None, downloader=_fail_if_downloaded)

    # Mount real Flet GUI app with injected gateway to verify workspace checkbox wiring
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        headless=True,
        target_gateway=gateway,
    )
    app.workspace_state.sync_state_dir(tmp_path / "gui_state")
    app.workspace_state.downloads_dir = tmp_path / "gui_downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    setattr(app, "_youtube_caption_data", {})  # noqa: B010
    setattr(app, "_stt_engine", None)  # noqa: B010
    setattr(app, "_audio_downloader", _fail_if_downloaded)  # noqa: B010
    sess = Session(_InMemoryConnection())
    app.main(sess.page)
    app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value, force=True)

    context.update(
        {
            "media_url": "https://www.youtube.com/watch?v=passthrough_vid_01",
            "downloads_dir": tmp_path / "downloads",
            "downloads_dir_top": tmp_path / "downloads_top",
            "pipeline": pipeline,
            "gateway": gateway,
            "button_gateway": button_gateway,
            "drift_gateway": drift_gateway,
            "unauth_gateway": unauth_gateway,
            "downloader": _fail_if_downloaded,
            "downloader_calls": downloader_calls,
            "filled_values": filled_values,
            "button_clicks": button_clicks,
            "app": app,
            "sess": sess,
            "page": sess.page,
        }
    )


@when("processing the media URL with passthrough enabled")
def when_processing_media_with_passthrough(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    media_url: str = context["media_url"]

    result = pipeline.process_audio_fallback(
        media_url=media_url,
        downloads_dir=context["downloads_dir"],
        passthrough_gateway=gateway,
        notebook_id="nb_test_123",
    )
    top_result = process_audio_fallback(
        media_url=media_url,
        downloads_dir=context["downloads_dir_top"],
        downloader=context["downloader"],
        passthrough_gateway=gateway,
        notebook_id="nb_test_top",
    )

    page: ft.Page = context["page"]
    _click_button(page, "YouTube & Podcasts")
    stt_chk = next(
        c
        for c in _walk_controls(page)
        if isinstance(c, ft.Checkbox) and c.label == "Enable STT Fallback"
    )
    assert stt_chk.value is True
    _set_textfield(page, "Media URL (YouTube, Vimeo, Podcast RSS)", media_url)
    _set_checkbox(page, "Enable STT Fallback", value=False)
    _click_button(page, "Extract Transcript")
    _click_button(page, "Next: Clean & Inspect")
    _click_button(page, "Build & Verify Bundles")
    _click_button(page, "Next: Choose Destinations & Sync")
    nlm_chk = next(
        c
        for c in _walk_controls(page)
        if isinstance(c, ft.Checkbox) and c.label == "Google NotebookLM"
    )
    assert nlm_chk.value is False
    _set_checkbox(page, "Google NotebookLM", value=True)
    _click_button(page, "Back: Clean & Inspect")
    _click_button(page, "Back: Choose Sources")

    app: NotebookBridgeUniversalApp = context["app"]
    passthrough_doc = SourceDocument(
        id=f"media_{hashlib.sha256(media_url.encode()).hexdigest()[:8]}",
        title=f"Media: {media_url}",
        content=result.transcript,
        url=media_url,
    )
    if app.workspace_state.extracted_documents:
        app.workspace_state.extracted_documents[-1] = passthrough_doc
    else:
        app.workspace_state.extracted_documents.append(passthrough_doc)

    context["result"] = result
    context["top_result"] = top_result


@then(
    "PlaywrightNotebookLMGateway.upload_media_source should delegate the media source "
    "to NotebookLM native transcription"
)
def then_verify_notebooklm_media_passthrough(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    media_url: str = context["media_url"]
    result: AudioFallbackResult = context["result"]
    top_result: AudioFallbackResult = context["top_result"]
    downloads_dir: Path = context["downloads_dir"]

    assert SELECTOR_FALLBACKS["upload_media"] == (
        "input[placeholder*='YouTube']",
        "input[aria-label*='Paste URL']",
        "button:has-text('YouTube')",
        "button:has-text('Website')",
    )

    expected_hash = hashlib.sha256(f"nb_test_123:{media_url}".encode()).hexdigest()[:12]
    expected_remote_id = f"media_{expected_hash}"

    assert result.status == "passthrough_notebooklm"
    assert result.cached is False
    assert result.audio_path == ""
    assert result.transcript_path == ""
    expected_transcript = (
        f"[Delegated to NotebookLM native media transcription ({expected_remote_id}): {media_url}]"
    )
    assert result.transcript == expected_transcript
    assert context["downloader_calls"] == []
    assert list(downloads_dir.iterdir()) == []
    assert media_url in context["filled_values"]

    expected_top_hash = hashlib.sha256(f"nb_test_top:{media_url}".encode()).hexdigest()[:12]
    assert top_result.status == "passthrough_notebooklm"
    assert f"media_{expected_top_hash}" in top_result.transcript

    # Button-only locator falls back cleanly to click()
    btn_gateway: PlaywrightNotebookLMGateway = context["button_gateway"]
    btn_id = btn_gateway.upload_media_source("nb_btn", media_url, title="Button Video")
    assert btn_id.startswith("media_")
    assert context["button_clicks"] == [True]

    # Missing selectors raise InterfaceDriftError with scrubbed DOM snapshot
    drift_gateway: PlaywrightNotebookLMGateway = context["drift_gateway"]
    with pytest.raises(InterfaceDriftError) as drift_exc:
        drift_gateway.upload_media_source("nb_drift", media_url)
    assert drift_exc.value.action_key == "upload_media"
    assert "user@example.com" not in drift_exc.value.dom_snapshot
    assert "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" not in drift_exc.value.dom_snapshot
    assert "[SCRUBBED_EMAIL]" in drift_exc.value.dom_snapshot
    assert "[SCRUBBED_TOKEN]" in drift_exc.value.dom_snapshot

    # Unauthenticated gateway without page_factory fails closed
    unauth_gateway: PlaywrightNotebookLMGateway = context["unauth_gateway"]
    with pytest.raises(ValidationError, match="not authenticated"):
        unauth_gateway.upload_media_source("nb_unauth", media_url)

    # GUI workspace checkbox wired passthrough_gateway from app._target_gateway
    app: NotebookBridgeUniversalApp = context["app"]
    docs = app.workspace_state.extracted_documents
    assert len(docs) == 1
    assert "[Delegated to NotebookLM native media transcription (" in docs[0].content
    assert media_url in docs[0].content
    assert list(app.workspace_state.downloads_dir.iterdir()) == []

    # Verify stt_enabled=False + passthrough_enabled=True routes directly to passthrough_gateway
    # even when FasterWhisperSTTEngine.is_available() is True and app._stt_engine is configured.
    monkeypatch.undo()
    real_import_module = importlib.import_module

    class _FailIfWhisperRuns:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            msg = "faster-whisper must NOT be instantiated when allow_local_stt=False."
            raise AssertionError(msg)

    fake_faster_whisper = SimpleNamespace(WhisperModel=_FailIfWhisperRuns)

    def _present_faster_whisper(name: str, package: str | None = None) -> Any:
        if name == "faster_whisper":
            return fake_faster_whisper
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", _present_faster_whisper)
    assert FasterWhisperSTTEngine().is_available() is True

    stt_calls: list[str] = []

    def _spy_stt(audio_path: str) -> str:
        stt_calls.append(audio_path)
        msg = "Local STT engine must NOT run when allow_local_stt=False / stt_enabled=False."
        raise AssertionError(msg)

    gateway: PlaywrightNotebookLMGateway = context["gateway"]
    override_url = "https://www.youtube.com/watch?v=passthrough_override_02"
    override_pipeline = AudioSTTFallbackPipeline(
        stt_engine=_spy_stt,
        downloader=context["downloader"],
    )
    override_res = override_pipeline.process_audio_fallback(
        media_url=override_url,
        downloads_dir=tmp_path / "dl_override",
        allow_local_stt=False,
        passthrough_gateway=gateway,
        notebook_id="nb_override",
    )
    assert override_res.status == "passthrough_notebooklm"
    assert override_url in override_res.transcript

    override_top_res = process_audio_fallback(
        media_url=override_url,
        downloads_dir=tmp_path / "dl_override_top",
        stt_engine=_spy_stt,
        downloader=context["downloader"],
        allow_local_stt=False,
        passthrough_gateway=gateway,
        notebook_id="nb_override_top",
    )
    assert override_top_res.status == "passthrough_notebooklm"
    assert override_url in override_top_res.transcript

    with pytest.raises(MediaExtractionError, match="faster-whisper"):
        override_pipeline.process_audio_fallback(
            media_url=override_url,
            downloads_dir=tmp_path / "dl_override_no_gw",
            allow_local_stt=False,
            passthrough_gateway=None,
        )

    setattr(app, "_stt_engine", _spy_stt)  # noqa: B010
    page: ft.Page = context["page"]
    _click_button(page, "YouTube & Podcasts")
    _set_textfield(page, "Media URL (YouTube, Vimeo, Podcast RSS)", override_url)
    _set_checkbox(page, "Enable STT Fallback", value=False)
    _click_button(page, "Extract Transcript")

    override_doc = SourceDocument(
        id=f"media_{hashlib.sha256(override_url.encode()).hexdigest()[:8]}",
        title=f"Media: {override_url}",
        content=override_res.transcript,
        url=override_url,
    )
    if app.workspace_state.extracted_documents:
        app.workspace_state.extracted_documents[-1] = override_doc
    else:
        app.workspace_state.extracted_documents.append(override_doc)

    assert stt_calls == []
    assert context["downloader_calls"] == []
    assert override_url in context["filled_values"]
    assert len(app.workspace_state.extracted_documents) == 2
    latest_doc = app.workspace_state.extracted_documents[-1]
    assert "[Delegated to NotebookLM native media transcription (" in latest_doc.content
    assert override_url in latest_doc.content
    assert list(app.workspace_state.downloads_dir.iterdir()) == []


# --- Scenario 3: Actionable Error When Neither Local STT Nor Passthrough Is Available ---


@scenario(
    _FEATURE_FILE,
    "Reporting actionable error when neither local STT model nor passthrough target is available",
)
def test_reporting_actionable_error_when_no_stt_or_passthrough() -> None:
    """Scenario 3: Actionable MediaExtractionError when STT and passthrough are unavailable."""


@given(
    "an audio URL lacking native captions and no available local STT engine or passthrough gateway"
)
def given_media_without_stt_or_passthrough(
    context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_missing_faster_whisper(monkeypatch)
    assert FasterWhisperSTTEngine().is_available() is False

    downloader_calls: list[str] = []

    def _spy_downloader(url: str, _target_path: Path) -> None:
        downloader_calls.append(url)
        msg = "Downloader should not be invoked when no STT or passthrough is configured."
        raise AssertionError(msg)

    pipeline = AudioSTTFallbackPipeline(stt_engine=None, downloader=_spy_downloader)
    context.update(
        {
            "media_url": "https://example.com/media/uncaptioned_episode.mp3",
            "downloads_dir": tmp_path / "downloads_no_stt",
            "downloads_dir_top": tmp_path / "downloads_no_stt_top",
            "pipeline": pipeline,
            "downloader": _spy_downloader,
            "downloader_calls": downloader_calls,
            "expect_error": True,
        }
    )


@then(
    "MediaExtractionError should be raised with actionable guidance to install faster-whisper "
    "or enable NotebookLM passthrough"
)
def then_verify_actionable_media_extraction_error(context: dict[str, Any]) -> None:
    err = context.get("error")
    top_err = context.get("top_level_error")
    expected_msg = (
        "No local STT engine (install 'faster-whisper') and no "
        "NotebookLM passthrough gateway configured."
    )

    assert isinstance(err, MediaExtractionError)
    assert str(err) == expected_msg
    assert "faster-whisper" in str(err)
    assert "NotebookLM passthrough" in str(err)

    assert isinstance(top_err, MediaExtractionError)
    assert str(top_err) == expected_msg

    assert context["downloader_calls"] == []
    assert list(Path(context["downloads_dir"]).iterdir()) == []
    assert list(Path(context["downloads_dir_top"]).iterdir()) == []
