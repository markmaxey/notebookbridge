from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.help_linker import HelpLinker

scenarios("../../features/setup_presets/gui_help_linker.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a HelpLinker configured with docs root directory")
def given_linker_with_docs_dir(context: dict[str, Any], tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    linker = HelpLinker(docs_dir=docs_dir)
    context["linker"] = linker


@when(parsers.parse('querying documentation URL for topic "{topic_str}"'))
def when_querying_doc_url(context: dict[str, Any], topic_str: str) -> None:
    linker: HelpLinker = context["linker"]
    context["url"] = linker.get_documentation_url(topic_str)


@then(parsers.parse('it should return a valid file path URL pointing to "{expected_suffix}"'))
def then_valid_doc_url(context: dict[str, Any], expected_suffix: str) -> None:
    url: str = context["url"]
    assert expected_suffix in url or url.endswith(expected_suffix)


@given("a HelpLinker pointing to an existing documentation file")
def given_linker_with_existing_docs_file(context: dict[str, Any], tmp_path: Path) -> None:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    guide = docs_dir / "USER_GUIDE.md"
    guide.write_text(
        "# User Guide\n\n"
        "## Gated Authentication\n"
        "Details on gated auth.\n\n"
        "## Troubleshooting Sync Errors\n"
        "Explaining sync error troubleshooting and state recovery.\n\n"
        "## Obsidian Vault Export\n"
        "Details on obsidian export.\n",
        encoding="utf-8",
    )
    linker = HelpLinker(docs_dir=docs_dir)
    context["linker"] = linker


@when(parsers.parse('reading help Markdown for topic "{topic_str}"'))
def when_reading_help_markdown(context: dict[str, Any], topic_str: str) -> None:
    linker: HelpLinker = context["linker"]
    context["markdown"] = linker.get_help_markdown(topic_str)


@then("it should return the section text explaining sync error troubleshooting")
def then_section_text_valid(context: dict[str, Any]) -> None:
    markdown: str = context["markdown"]
    assert "sync error troubleshooting" in markdown.lower()


@given("a HelpLinker with a mock browser opener callback")
def given_linker_with_mock_browser(context: dict[str, Any]) -> None:
    opened_urls: list[str] = []

    def mock_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    linker = HelpLinker(browser_opener=mock_opener)
    context["linker"] = linker
    context["opened_urls"] = opened_urls


@when(parsers.parse('open_help_in_browser is called for topic "{topic_str}"'))
def when_open_help_in_browser(context: dict[str, Any], topic_str: str) -> None:
    linker: HelpLinker = context["linker"]
    context["result"] = linker.open_help_in_browser(topic_str)


@then("the browser opener callback should be called with the target documentation URL")
def then_browser_opener_called(context: dict[str, Any]) -> None:
    assert context["result"] is True
    opened_urls: list[str] = context["opened_urls"]
    assert len(opened_urls) == 1
    assert "obsidian-vault-export" in opened_urls[0]

    # Verify open_topic renders local HTML anchor viewer without Windows #fragment ShellExecute bug
    linker: HelpLinker = context["linker"]
    res = linker.open_topic("OBSIDIAN_EXPORT")
    assert res is True
    assert len(opened_urls) == 2
    opened_topic_url = opened_urls[1]
    assert "notebookbridge_help_obsidian-vault-export" in opened_topic_url
    assert opened_topic_url.endswith(".html")
    assert not opened_topic_url.endswith("#obsidian-vault-export")
