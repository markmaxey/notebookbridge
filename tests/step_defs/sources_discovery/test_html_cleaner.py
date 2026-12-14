"""BDD step definitions for HTML content cleaning and RSS feed discovery feature."""

from typing import Any

from pytest_bdd import given, scenarios, then, when

from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds

scenarios("../../features/sources_discovery/html_cleaner.feature")


@given(
    "a raw HTML payload containing headers, article text, and footer ads",
    target_fixture="context",
)
def given_raw_html_payload() -> dict[str, Any]:
    raw_html = """<!DOCTYPE html>
<html>
<head><title>Test Article</title></head>
<body>
  <header><nav>Header Navigation Links</nav></header>
  <main>
    <h1>Main Article Title</h1>
    <p>This is the main content of the article with important details
    and information about the topic being discussed in depth.</p>
  </main>
  <footer><div class="ad">Buy our sponsored product now!</div></footer>
</body>
</html>"""
    return {"raw_html": raw_html, "cleaned_markdown": "", "rss_feeds": []}


@when("cleaning the HTML to markdown")
def when_cleaning_html_to_markdown(context: dict[str, Any]) -> None:
    context["cleaned_markdown"] = clean_html_to_markdown(
        context["raw_html"], url="https://example.com/article"
    )


@then("the resulting text should contain the article body and exclude header nav and ads")
def then_check_cleaned_markdown(context: dict[str, Any]) -> None:
    markdown = context["cleaned_markdown"]
    assert "Main Article Title" in markdown or "main content of the article" in markdown
    assert "Header Navigation Links" not in markdown
    assert "sponsored product" not in markdown


@given(
    "an HTML document with RSS and Atom link tags in the head",
    target_fixture="context",
)
def given_html_with_rss_and_atom() -> dict[str, Any]:
    raw_html = """<!DOCTYPE html>
<html>
<head>
  <link rel="alternate" type="application/rss+xml" title="RSS Feed" href="/feed.xml" />
  <link rel="alternate" type="application/atom+xml" title="Atom Feed"
        href="https://example.com/blog/atom.xml" />
  <link rel="stylesheet" href="/style.css" />
</head>
<body><h1>Blog</h1></body>
</html>"""
    return {"raw_html": raw_html, "rss_feeds": []}


@when('scanning for RSS feeds with base URL "https://example.com/blog/"')
def when_scanning_for_rss_feeds(context: dict[str, Any]) -> None:
    context["rss_feeds"] = discover_rss_feeds(
        context["raw_html"], base_url="https://example.com/blog/"
    )


@then("it should return a list containing absolute feed URLs")
def then_check_rss_feeds(context: dict[str, Any]) -> None:
    feeds = context["rss_feeds"]
    assert "https://example.com/feed.xml" in feeds
    assert "https://example.com/blog/atom.xml" in feeds
