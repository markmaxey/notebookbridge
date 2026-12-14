"""BDD step definitions for Layer 11.8 NotebookBridge Presets Library & Virality Share Engine."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.presets.library import BUILTIN_PRESETS, PresetLibrary
from notebookbridge.presets.virality import ViralityShareEngine

scenarios("../../features/setup_presets/presets_virality.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a PresetLibrary instance", target_fixture="context")
def given_preset_library() -> dict[str, Any]:
    return {"library": PresetLibrary()}


@given("a ViralityShareEngine instance", target_fixture="context")
def given_virality_share_engine() -> dict[str, Any]:
    return {"engine": ViralityShareEngine()}


@given(parsers.parse('a custom preset named "{preset_name}" registered in library'))
def given_custom_preset_registered(context: dict[str, Any], preset_name: str) -> None:
    lib: PresetLibrary = context["library"]
    config = {
        "name": preset_name,
        "description": f"Custom {preset_name} description",
        "boilerplate_clean_level": "high",
        "max_bundle_bytes": 10000000,
        "deduplication_mode": "exact",
        "target_provider": "notebooklm",
    }
    lib.register_preset(preset_name, config)
    context["custom_preset_config"] = config


@given(parsers.parse('a preset configuration for "{preset_name}"'))
def given_preset_config_for_name(context: dict[str, Any], preset_name: str) -> None:
    context["preset_name"] = preset_name
    context["config"] = BUILTIN_PRESETS[preset_name]


@when("requesting all available presets")
def when_requesting_all_available_presets(context: dict[str, Any]) -> None:
    lib: PresetLibrary = context["library"]
    context["preset_list"] = lib.list_presets()


@when(
    parsers.parse(
        'registering a custom preset named "{name}" with max bundle bytes '
        '{max_bytes:d} and provider "{provider}"'
    )
)
def when_registering_custom_preset(
    context: dict[str, Any], name: str, max_bytes: int, provider: str
) -> None:
    lib: PresetLibrary = context["library"]
    config = {
        "name": name,
        "description": "Registered via test step",
        "boilerplate_clean_level": "medium",
        "max_bundle_bytes": max_bytes,
        "deduplication_mode": "exact",
        "target_provider": provider,
    }
    lib.register_preset(name, config)


@when(parsers.parse('exporting preset "{preset_name}" to a JSON file'))
def when_exporting_preset_json(context: dict[str, Any], preset_name: str, tmp_path: Path) -> None:
    lib: PresetLibrary = context["library"]
    file_path = tmp_path / f"{preset_name}.json"
    exported_path = lib.export_preset_json(preset_name, file_path)
    context["exported_path"] = exported_path


@when("importing the preset from the JSON file into a new PresetLibrary instance")
def when_importing_preset_json(context: dict[str, Any]) -> None:
    exported_path: Path = context["exported_path"]
    new_lib = PresetLibrary(presets={})
    imported_config = new_lib.import_preset_json(exported_path)
    context["new_library"] = new_lib
    context["imported_config"] = imported_config


@when(parsers.parse('generating a share link with base URL "{base_url}"'))
def when_generating_share_link(context: dict[str, Any], base_url: str) -> None:
    engine: ViralityShareEngine = context["engine"]
    preset_name: str = context["preset_name"]
    config: dict[str, Any] = context["config"]
    share_url = engine.generate_share_link(preset_name, config, base_url=base_url)
    context["share_url"] = share_url


@when("decoding the generated share link")
def when_decoding_generated_share_link(context: dict[str, Any]) -> None:
    engine: ViralityShareEngine = context["engine"]
    share_url: str = context["share_url"]
    decoded = engine.decode_share_link(share_url)
    context["decoded"] = decoded


@when(
    parsers.parse(
        'generating social share snippets for preset "{preset_name}" with share URL "{share_url}"'
    )
)
def when_generating_social_share_snippets(
    context: dict[str, Any], preset_name: str, share_url: str
) -> None:
    engine: ViralityShareEngine = context["engine"]
    snippets = engine.generate_social_share_snippet(preset_name, share_url)
    context["snippets"] = snippets


@then(parsers.parse('the preset list should contain "{p1}", "{p2}", "{p3}", "{p4}", and "{p5}"'))
def then_preset_list_contains(
    context: dict[str, Any], p1: str, p2: str, p3: str, p4: str, p5: str
) -> None:
    preset_list: list[str] = context["preset_list"]
    for p in [p1, p2, p3, p4, p5]:
        assert p in preset_list


@then(
    parsers.parse(
        'getting preset "{preset_name}" should return target provider "{expected_provider}" '
        "and max bundle bytes {expected_bytes:d}"
    )
)
def then_getting_preset_details(
    context: dict[str, Any],
    preset_name: str,
    expected_provider: str,
    expected_bytes: int,
) -> None:
    lib: PresetLibrary = context["library"]
    preset = lib.get_preset(preset_name)
    assert preset["target_provider"] == expected_provider
    assert preset["max_bundle_bytes"] == expected_bytes


@then(parsers.parse('preset "{preset_name}" should be present in the preset list'))
def then_preset_present_in_list(context: dict[str, Any], preset_name: str) -> None:
    lib: PresetLibrary = context["library"]
    assert preset_name in lib.list_presets()


@then(
    parsers.parse(
        'getting preset "{preset_name}" should return max bundle bytes {expected_bytes:d}'
    )
)
def then_getting_preset_max_bytes(
    context: dict[str, Any], preset_name: str, expected_bytes: int
) -> None:
    lib: PresetLibrary = context["library"]
    preset = lib.get_preset(preset_name)
    assert preset["max_bundle_bytes"] == expected_bytes


@then(parsers.parse('the new PresetLibrary instance should contain preset "{preset_name}"'))
def then_new_library_contains_preset(context: dict[str, Any], preset_name: str) -> None:
    new_lib: PresetLibrary = context["new_library"]
    assert preset_name in new_lib.list_presets()


@then(parsers.parse('the generated share link should start with "{prefix}"'))
def then_share_link_starts_with(context: dict[str, Any], prefix: str) -> None:
    share_url: str = context["share_url"]
    assert share_url.startswith(prefix)


@then(parsers.parse('the decoded configuration should match preset "{preset_name}"'))
def then_decoded_matches_preset(context: dict[str, Any], preset_name: str) -> None:
    decoded: dict[str, Any] = context["decoded"]
    expected: dict[str, Any] = BUILTIN_PRESETS[preset_name]
    assert decoded["name"] == preset_name
    assert decoded["target_provider"] == expected["target_provider"]
    assert decoded["max_bundle_bytes"] == expected["max_bundle_bytes"]


@then(parsers.parse('the social share snippets should include "{k1}", "{k2}", "{k3}", and "{k4}"'))
def then_snippets_include_keys(context: dict[str, Any], k1: str, k2: str, k3: str, k4: str) -> None:
    snippets: dict[str, str] = context["snippets"]
    for k in [k1, k2, k3, k4]:
        assert k in snippets


@then(parsers.parse('the badge snippet should contain "{text}"'))
def then_badge_snippet_contains(context: dict[str, Any], text: str) -> None:
    snippets: dict[str, str] = context["snippets"]
    badge_snippet = snippets["badge"]
    assert text in badge_snippet
