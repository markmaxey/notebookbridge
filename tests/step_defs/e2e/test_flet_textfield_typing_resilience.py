"""Regression BDD tests for Issue #65: Flutter Web keyboard typing race resilience."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, scenario, then, when

from tests.e2e.gui import flet_helpers

if TYPE_CHECKING:
    import pytest

_FEATURE = "../../features/e2e/flet_textfield_typing_resilience.feature"


@scenario(
    _FEATURE,
    "Retry and pace keystrokes when Flutter Web drops leading characters on first attempt",
)
def test_retry_and_pace_when_leading_chars_dropped() -> None:
    """Reproduce macos-15-intel leading-character drop and verify retry + pacing recovery."""


class _FakeKeyboard:
    def __init__(self, page: _FakePage) -> None:
        self._page = page
        self.type_calls: list[dict[str, Any]] = []
        self.pressed: list[str] = []

    def press(self, key: str) -> None:
        self.pressed.append(key)
        if key == "Backspace":
            self._page.field.current_value = ""

    def type(self, text: str, **kwargs: Any) -> None:
        self.type_calls.append({"text": text, **kwargs})
        attempt = len(self.type_calls)
        if attempt == 1:
            # Simulate Flutter Web text channel dropping leading "Cl" on first attempt
            self._page.field.current_value = text[2:]
        else:
            self._page.field.current_value = text
        self._page.record_ws_frame(self._page.field.current_value.encode("utf-8"))


class _FakeMouse:
    def move(self, _x: float, _y: float) -> None:
        return None

    def wheel(self, _dx: float, _dy: float) -> None:
        return None


class _FakeField:
    def __init__(self) -> None:
        self.current_value = "Initial"

    def wait_for(self, **_kwargs: Any) -> None:
        return None

    def scroll_into_view_if_needed(self, **_kwargs: Any) -> None:
        return None

    def bounding_box(self) -> dict[str, float]:
        return {"x": 100.0, "y": 200.0, "width": 320.0, "height": 48.0}

    def input_value(self) -> str:
        return self.current_value

    def evaluate(self, _script: str) -> Any:
        return True


class _FakePage:
    def __init__(self) -> None:
        self.field = _FakeField()
        self.keyboard = _FakeKeyboard(self)
        self.mouse = _FakeMouse()
        self.viewport_size = {"width": 1280, "height": 720}
        self._flet_ws_sent_frames: list[bytes] = []
        self.eval_scripts: list[str] = []
        self.wait_functions: list[str] = []

    def record_ws_frame(self, payload: bytes) -> None:
        self._flet_ws_sent_frames.append(payload)

    def evaluate(self, script: str, *_args: Any) -> Any:
        self.eval_scripts.append(script)
        return True

    def wait_for_function(self, script: str, **_kwargs: Any) -> None:
        self.wait_functions.append(script)


@given(
    "a simulated Flutter Web Page where the first unpaced or unsettled typing attempt "
    "drops leading characters",
    target_fixture="typing_ctx",
)
def given_simulated_flutter_page(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    page = _FakePage()
    focus_calls = 0

    class _FakeExpect:
        def __init__(self, target: Any) -> None:
            self._target = target

        def to_have_value(self, expected: str, **_kwargs: Any) -> None:
            actual = self._target.input_value()
            if actual != expected:
                msg = f"Expected {expected!r}, got {actual!r}"
                raise AssertionError(msg)

    monkeypatch.setattr(flet_helpers, "expect", _FakeExpect)

    def _custom_focus_clear(pg: Any, fld: Any, *, is_last_attempt: bool) -> bool:
        nonlocal focus_calls
        focus_calls += 1
        return flet_helpers._settle_and_clear_flet_textfield(  # noqa: SLF001
            pg, fld, is_last_attempt=is_last_attempt
        )

    return {
        "page": page,
        "focus_clear_fn": _custom_focus_clear,
        "get_focus_calls": lambda: focus_calls,
    }


@when(
    'the shared Flet TextField typing helper enters "Cloud Arch Compacted E2E" '
    "with a custom radio-safe focus callback"
)
def when_shared_helper_types(typing_ctx: dict[str, Any]) -> None:
    result = flet_helpers._type_resolved_flet_textfield(  # noqa: SLF001
        typing_ctx["page"],
        typing_ctx["page"].field,
        "New Compacted Notebook Name",
        "Cloud Arch Compacted E2E",
        focus_clear_fn=typing_ctx["focus_clear_fn"],
    )
    typing_ctx["result"] = result


@then(
    "keyboard.type uses positive keystroke delay, retries after clearing the partial value, "
    'and persists "Cloud Arch Compacted E2E"'
)
def then_retry_and_delay_persists(typing_ctx: dict[str, Any]) -> None:
    page: _FakePage = typing_ctx["page"]
    assert typing_ctx["result"] == "Cloud Arch Compacted E2E"
    assert page.field.input_value() == "Cloud Arch Compacted E2E"
    assert len(page.keyboard.type_calls) == 2
    assert all(call.get("delay", 0) > 0 for call in page.keyboard.type_calls)
    assert typing_ctx["get_focus_calls"]() == 2
    assert any("requestAnimationFrame" in s for s in page.eval_scripts)
    assert any("activeElement" in s for s in page.wait_functions)
    assert b"Cloud Arch Compacted E2E" in page._flet_ws_sent_frames[-1]  # noqa: SLF001


@then(
    "_type_compact_name_field delegates typing to the shared resilient helper rather than "
    "bare single-shot keyboard.type"
)
def then_compact_helper_delegates() -> None:
    cmp_mrg_path = Path(__file__).resolve().parents[1] / "e2e" / "test_cap41_journeys_cmp_mrg.py"
    tree = ast.parse(cmp_mrg_path.read_text(encoding="utf-8"))
    fn = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_type_compact_name_field"
    )
    called_names = {
        node.func.id
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    dotted_calls = {
        f"{node.func.value.id}.{node.func.attr}"
        for node in ast.walk(fn)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
    }
    assert "_type_resolved_flet_textfield" in called_names
    assert "keyboard.type" not in dotted_calls
