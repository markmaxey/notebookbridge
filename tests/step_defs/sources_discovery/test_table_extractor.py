"""BDD step definitions for table extractor and markdown converter feature."""

from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.extractors.tables import MarkdownTableConverter, TableExtractor

scenarios("../../features/sources_discovery/table_extractor.feature")


@given(
    'headers ["Name", "Role", "Department"] and matrix rows',
    target_fixture="context",
)
def given_headers_and_matrix_rows() -> dict[str, Any]:
    headers = ["Name", "Role", "Department"]
    rows = [
        ["Alice", "Engineer", "Platform"],
        ["Bob", "Designer", "UX"],
    ]
    return {
        "headers": headers,
        "rows": rows,
        "result_markdown": "",
        "converter": MarkdownTableConverter(),
    }


@when("converting matrix to markdown")
def when_converting_matrix_to_markdown(context: dict[str, Any]) -> None:
    context["result_markdown"] = MarkdownTableConverter.matrix_to_markdown(
        context["headers"], context["rows"]
    )


@then("the formatted output should be a valid GFM Markdown table with headers and rows")
def then_check_gfm_markdown_table(context: dict[str, Any]) -> None:
    output = context["result_markdown"]
    assert "| Name | Role | Department |" in output
    assert "| --- | --- | --- |" in output
    assert "| Alice | Engineer | Platform |" in output
    assert "| Bob | Designer | UX |" in output


@given("an HTML document containing table elements", target_fixture="context")
def given_html_with_tables() -> dict[str, Any]:
    html_content = """<!DOCTYPE html>
<html>
<body>
  <h2>Summary Table</h2>
  <table>
    <thead>
      <tr><th>Item</th><th>Price</th><th>Stock</th></tr>
    </thead>
    <tbody>
      <tr><td>Laptop</td><td>$1200</td><td>15</td></tr>
      <tr><td>Monitor</td><td>$300</td><td>40</td></tr>
    </tbody>
  </table>
</body>
</html>"""
    return {"html_content": html_content, "extracted_tables": [], "extractor": TableExtractor()}


@when("extracting HTML tables")
def when_extracting_html_tables(context: dict[str, Any]) -> None:
    extractor: TableExtractor = context["extractor"]
    context["extracted_tables"] = extractor.extract_html_tables(context["html_content"])


@then("it should return a list of GFM Markdown formatted table strings")
def then_check_extracted_tables(context: dict[str, Any]) -> None:
    tables = context["extracted_tables"]
    assert len(tables) == 1
    table_md = tables[0]
    assert "| Item | Price | Stock |" in table_md
    assert "| --- | --- | --- |" in table_md
    assert "| Laptop | $1200 | 15 |" in table_md
    assert "| Monitor | $300 | 40 |" in table_md
