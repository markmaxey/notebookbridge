import json
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.desktop_installer import DesktopInstallerGenerator, DmgConfig

scenarios("../../features/packaging_ci/desktop_installer.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a DesktopInstallerGenerator instance")
def given_desktop_installer_generator(context: dict[str, Any]) -> None:
    context["generator"] = DesktopInstallerGenerator()


@when(
    parsers.parse(
        'generating a desktop shortcut for application "{app_name}" '
        'with command "{exec_cmd}" and icon "{icon_path}"'
    )
)
def when_generating_desktop_shortcut(
    context: dict[str, Any], app_name: str, exec_cmd: str, icon_path: str
) -> None:
    gen: DesktopInstallerGenerator = context["generator"]
    context["shortcut"] = gen.generate_desktop_shortcut(
        app_name=app_name, exec_cmd=exec_cmd, icon_path=icon_path
    )


@then(parsers.parse('the generated shortcut should contain "{expected}"'))
def then_shortcut_contains(context: dict[str, Any], expected: str) -> None:
    shortcut: str = context["shortcut"]
    assert expected in shortcut


@then(parsers.parse('the shortcut should contain "{expected}"'))
def then_shortcut_contains_line(context: dict[str, Any], expected: str) -> None:
    shortcut: str = context["shortcut"]
    assert expected in shortcut


@when(
    parsers.parse('generating a WiX MSI spec for application "{app_name}" with version "{version}"')
)
def when_generating_wix_msi_spec(context: dict[str, Any], app_name: str, version: str) -> None:
    gen: DesktopInstallerGenerator = context["generator"]
    context["xml"] = gen.generate_wix_msi_spec(app_name=app_name, version=version)


@then(parsers.parse('the generated XML string should contain "{expected}"'))
def then_xml_contains(context: dict[str, Any], expected: str) -> None:
    xml: str = context["xml"]
    assert expected in xml


@then(parsers.parse("the XML string should contain '{expected}'"))
def then_xml_contains_attr(context: dict[str, Any], expected: str) -> None:
    xml: str = context["xml"]
    assert expected in xml


@when(
    parsers.parse(
        'generating a DMG spec for application bundle "{app_bundle}" with title "{title}"'
    )
)
def when_generating_dmg_spec(context: dict[str, Any], app_bundle: str, title: str) -> None:
    gen: DesktopInstallerGenerator = context["generator"]
    context["dmg_json"] = gen.generate_dmg_spec(title=title, app_bundle=app_bundle)


@then("the generated spec should be valid JSON")
def then_spec_is_valid_json(context: dict[str, Any]) -> None:
    dmg_json: str = context["dmg_json"]
    parsed = json.loads(dmg_json)
    context["parsed_json"] = parsed
    assert isinstance(parsed, dict)


@then(parsers.parse('the JSON spec should contain title "{title}"'))
def then_json_spec_title(context: dict[str, Any], title: str) -> None:
    parsed: dict[str, Any] = context["parsed_json"]
    assert parsed.get("title") == title


@then(parsers.parse('the JSON spec contents should include app path "{app_bundle}"'))
def then_json_spec_contents_app_path(context: dict[str, Any], app_bundle: str) -> None:
    parsed: dict[str, Any] = context["parsed_json"]
    contents = parsed.get("contents", [])
    app_entry = next((item for item in contents if item.get("path") == app_bundle), None)
    assert app_entry is not None


@when("generating default desktop shortcut, WiX MSI, and DMG installer configs")
def when_generating_default_configs(context: dict[str, Any]) -> None:
    gen: DesktopInstallerGenerator = context["generator"]
    context["default_shortcut"] = gen.generate_desktop_shortcut()
    context["default_wix"] = gen.generate_wix_msi_spec()
    context["default_dmg_json"] = gen.generate_dmg_spec()
    context["default_dmg_cfg"] = DmgConfig()


@then("the default shortcut uses NotebookBridge Desktop and notebookbridge-gui")
def then_default_shortcut_rebranded(context: dict[str, Any]) -> None:
    shortcut: str = context["default_shortcut"]
    assert "Name=NotebookBridge Desktop" in shortcut
    assert "Exec=notebookbridge-gui" in shortcut
    assert "notebookbridge.png" in shortcut
    assert "NotebookLM" not in shortcut


@then(
    "the default WiX MSI XML uses NotebookBridge Desktop, "
    "notebookbridge-gui.exe, _internal, and ComponentGroup"
)
def then_default_wix_rebranded_onedir(context: dict[str, Any]) -> None:
    xml: str = context["default_wix"]
    assert 'Name="NotebookBridge Desktop"' in xml
    assert 'Manufacturer="NotebookBridge Community"' in xml
    assert "notebookbridge-gui.exe" in xml
    assert "_internal" in xml
    assert "<ComponentGroup" in xml
    assert "NotebookLM" not in xml


@then(
    "the default DMG spec and DmgConfig use NotebookBridge Desktop, "
    "NotebookBridge.app, and notebookbridge.icns"
)
def then_default_dmg_rebranded(context: dict[str, Any]) -> None:
    dmg_cfg: DmgConfig = context["default_dmg_cfg"]
    assert dmg_cfg.title == "NotebookBridge Desktop"
    assert dmg_cfg.icon == "notebookbridge.icns"
    assert dmg_cfg.app_bundle == "NotebookBridge.app"

    parsed = json.loads(context["default_dmg_json"])
    assert parsed["title"] == "NotebookBridge Desktop"
    assert parsed["icon"] == "notebookbridge.icns"
    assert any(item.get("path") == "NotebookBridge.app" for item in parsed.get("contents", []))
