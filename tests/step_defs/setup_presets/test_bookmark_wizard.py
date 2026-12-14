from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.bookmark_wizard import BookmarkImporter, VisualSetupWizard, VisualStep

scenarios("../../features/setup_presets/bookmark_wizard.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a BookmarkImporter instance")
def given_bookmark_importer(context: dict[str, Any]) -> None:
    context["importer"] = BookmarkImporter()


@when("parsing Netscape HTML bookmark content:")
def when_parsing_netscape_html(context: dict[str, Any], docstring: str) -> None:
    importer: BookmarkImporter = context["importer"]
    context["bookmarks"] = importer.parse_html_bookmarks(docstring)


@then(parsers.parse("it should extract {count:d} bookmarks"))
def then_extract_bookmark_count(context: dict[str, Any], count: int) -> None:
    bookmarks: list[dict[str, str]] = context["bookmarks"]
    assert len(bookmarks) == count


@then(parsers.parse('the first bookmark title should be "{title}"'))
def then_first_bookmark_title(context: dict[str, Any], title: str) -> None:
    bookmarks: list[dict[str, str]] = context["bookmarks"]
    assert bookmarks[0]["title"] == title


@then(parsers.parse('the first bookmark URL should be "{url}"'))
def then_first_bookmark_url(context: dict[str, Any], url: str) -> None:
    bookmarks: list[dict[str, str]] = context["bookmarks"]
    assert bookmarks[0]["url"] == url


@then(parsers.parse('the first bookmark folder should be "{folder}"'))
def then_first_bookmark_folder(context: dict[str, Any], folder: str) -> None:
    bookmarks: list[dict[str, str]] = context["bookmarks"]
    assert bookmarks[0]["folder"] == folder


@when("parsing Chrome JSON bookmark content:")
def when_parsing_chrome_json(context: dict[str, Any], docstring: str) -> None:
    importer: BookmarkImporter = context["importer"]
    context["bookmarks"] = importer.parse_json_bookmarks(docstring)


@then(parsers.parse('the list of extracted bookmark URLs should contain "{url}"'))
def then_extracted_urls_contain(context: dict[str, Any], url: str) -> None:
    bookmarks: list[dict[str, str]] = context["bookmarks"]
    urls = [b["url"] for b in bookmarks]
    assert url in urls


@given("a new VisualSetupWizard instance")
def given_visual_setup_wizard(context: dict[str, Any]) -> None:
    context["wizard"] = VisualSetupWizard()


@when(parsers.parse('requesting instructions for current step "{step_name}"'))
def when_requesting_step_instructions(context: dict[str, Any], step_name: str) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    step = VisualStep[step_name]
    context["instructions"] = wizard.get_step_instructions(step)


@then(parsers.parse('the step instructions should mention "{phrase}"'))
def then_instructions_mention(context: dict[str, Any], phrase: str) -> None:
    instructions: str = context["instructions"]
    assert phrase in instructions


@when("advancing the visual wizard to account credentials step")
def when_advancing_to_credentials(context: dict[str, Any]) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    advanced = wizard.advance_visual_step()
    assert advanced
    assert wizard.current_visual_step == VisualStep.ACCOUNT_CREDENTIALS


@when(parsers.parse('updating account credentials with email "{email}" and name "{name}"'))
def when_updating_credentials(context: dict[str, Any], email: str, name: str) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    wizard.update_config(primary_email=email, name=name)


@when(parsers.parse('importing HTML bookmark "{url}" with title "{title}"'))
def when_importing_html_bookmark(context: dict[str, Any], url: str, title: str) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    html_content = f'<DL><DT><A HREF="{url}">{title}</A></DL>'
    wizard.import_html_bookmarks(html_content)


@when("queuing imported bookmarks")
def when_queuing_bookmarks(context: dict[str, Any]) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    context["queued_count"] = wizard.queue_imported_bookmarks()


@then(parsers.parse('the queued URLs list should contain "{url}"'))
def then_queued_urls_contain(context: dict[str, Any], url: str) -> None:
    wizard: VisualSetupWizard = context["wizard"]
    assert url in wizard.queued_urls


@then(parsers.parse("the queued count should be {count:d}"))
def then_queued_count(context: dict[str, Any], count: int) -> None:
    queued_count: int = context["queued_count"]
    assert queued_count == count
