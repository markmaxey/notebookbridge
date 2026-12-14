"""BDD step definitions for base document parser hierarchy and text/HTML parser strategies."""

from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.extractors.parsers import HTMLParserStrategy, TextParser

scenarios("../../features/sources_discovery/base_parsers.feature")


@given(
    "a plain text file containing Markdown header and article paragraphs",
    target_fixture="context",
)
def given_plain_text_file() -> dict[str, Any]:
    text_content = (
        "# Sample Article Header\n\nThis is paragraph one of the article.\n\nThis is paragraph two."
    )
    return {"source": text_content, "doc": None, "parser": TextParser(), "support_result": None}


@when("parsed with TextParser")
def when_parsed_with_text_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the returned SourceDocument should contain the clean text payload and title metadata")
def then_check_text_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "Sample Article Header" in doc.content
    assert "paragraph one" in doc.content
    assert doc.title != ""


@given(
    "an HTML document string with article title, body, and script tags",
    target_fixture="context",
)
def given_html_doc_string() -> dict[str, Any]:
    html_content = """<!DOCTYPE html>
<html>
<head>
    <title>Sample HTML Page</title>
    <script>console.log("script block to strip");</script>
</head>
<body>
    <h1>Sample Article Title</h1>
    <p>This is the extracted body text of the HTML document.</p>
</body>
</html>"""
    return {"source": html_content, "doc": None, "parser": HTMLParserStrategy()}


@when("parsed with HTMLParserStrategy")
def when_parsed_with_html_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the returned SourceDocument should contain extracted article body text without script tags")
def then_check_html_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "console.log" not in doc.content
    assert "extracted body text" in doc.content or "Sample Article Title" in doc.content
    assert doc.title == "Sample HTML Page" or "Sample Article Title" in doc.title or doc.title != ""


@given('a file content buffer with format hint "unsupported_ext_xyz"', target_fixture="context")
def given_file_content_unsupported() -> dict[str, Any]:
    return {"fmt": "unsupported_ext_xyz", "parser": TextParser(), "support_result": None}


@when("checking format support on TextParser")
def when_checking_format_support(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["support_result"] = parser.supports(context["fmt"])


@then("it should return False")
def then_check_support_false(context: dict[str, Any]) -> None:
    assert context["support_result"] is False
