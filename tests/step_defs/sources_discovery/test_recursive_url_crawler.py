"""Step definitions for Recursive Document URL Link Scraper BDD features."""

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.recursive_url_crawler import (
    RecursiveUrlCrawler,
    extract_anchor_links,
)

scenarios("../../features/sources_discovery/recursive_url_crawler.feature")


@given("a network of interlinked document pages", target_fixture="pages_network")
def pages_network_fixture() -> dict[str, str]:
    return {
        "http://example.com/start": (
            '<html><body><a href="http://example.com/level1-a">L1A</a>'
            ' <a href="http://example.com/level1-b">L1B</a></body></html>'
        ),
        "http://example.com/level1-a": (
            '<html><body><a href="http://example.com/level2-a">L2A</a></body></html>'
        ),
        "http://example.com/level1-b": (
            '<html><body><a href="http://example.com/level2-b">L2B</a></body></html>'
        ),
        "http://example.com/level2-a": (
            '<html><body><a href="http://example.com/level3-a">L3A</a></body></html>'
        ),
        "http://example.com/level2-b": "<html><body>End page</body></html>",
        "http://example.com/level3-a": "<html><body>Deepest page</body></html>",
    }


@given(
    "a RecursiveUrlCrawler with max_depth 2 and max_pages_per_domain 10",
    target_fixture="depth2_crawler",
)
def depth2_crawler_fixture(pages_network: dict[str, str]) -> RecursiveUrlCrawler:
    def mock_fetcher(url: str) -> SourceDocument | None:
        content = pages_network.get(url)
        if content is None:
            return None
        meta = ContextMetadata(source_url=url, title=f"Doc {url}")
        return SourceDocument(url=url, title=f"Doc {url}", content=content, metadata=meta)

    return RecursiveUrlCrawler(max_pages_per_domain=10, max_depth=2, fetcher=mock_fetcher)


@when(
    'crawling starting from seed URL "http://example.com/start"',
    target_fixture="crawled_docs",
)
def crawl_seed_start(depth2_crawler: RecursiveUrlCrawler) -> list[SourceDocument]:
    return depth2_crawler.crawl("http://example.com/start")


@then("it should return a list of SourceDocument objects up to depth 2")
def verify_crawled_depth(crawled_docs: list[SourceDocument]) -> None:
    urls = {doc.url for doc in crawled_docs}
    assert "http://example.com/start" in urls
    assert "http://example.com/level1-a" in urls
    assert "http://example.com/level1-b" in urls
    assert "http://example.com/level2-a" in urls
    assert "http://example.com/level2-b" in urls
    # Depth 3 page should NOT be included because max_depth=2
    assert "http://example.com/level3-a" not in urls


@then("all extracted documents should belong to the crawled pages")
def verify_document_types(crawled_docs: list[SourceDocument]) -> None:
    assert len(crawled_docs) == 5
    for doc in crawled_docs:
        assert isinstance(doc, SourceDocument)
        assert doc.url.startswith("http://example.com/")


@given(
    "a circular link structure where Page A links to Page B and Page B links to Page A",
    target_fixture="circular_network",
)
def circular_network_fixture() -> dict[str, str]:
    return {
        "http://example.com/pageA": (
            '<html><body><a href="http://example.com/pageB">Page B</a></body></html>'
        ),
        "http://example.com/pageB": (
            '<html><body><a href="http://example.com/pageA">Page A</a></body></html>'
        ),
    }


@given(
    "a RecursiveUrlCrawler with max_depth 5 and max_pages_per_domain 10",
    target_fixture="circular_crawler",
)
def circular_crawler_fixture(circular_network: dict[str, str]) -> RecursiveUrlCrawler:
    def mock_fetcher(url: str) -> SourceDocument | None:
        content = circular_network.get(url)
        if content is None:
            return None
        return SourceDocument(url=url, title=url, content=content)

    return RecursiveUrlCrawler(max_pages_per_domain=10, max_depth=5, fetcher=mock_fetcher)


@when(
    'crawling starting from seed URL "http://example.com/pageA"',
    target_fixture="circular_crawled_docs",
)
def crawl_circular(circular_crawler: RecursiveUrlCrawler) -> list[SourceDocument]:
    return circular_crawler.crawl("http://example.com/pageA")


@then("the crawler should terminate without infinite loop")
def verify_circular_termination(circular_crawled_docs: list[SourceDocument]) -> None:
    assert isinstance(circular_crawled_docs, list)


@then("exactly 2 unique SourceDocument objects should be returned")
def verify_circular_count(circular_crawled_docs: list[SourceDocument]) -> None:
    assert len(circular_crawled_docs) == 2
    urls = {doc.url for doc in circular_crawled_docs}
    assert urls == {"http://example.com/pageA", "http://example.com/pageB"}


@given("a domain with 15 interlinked pages", target_fixture="domain_15_pages")
def domain_15_pages_fixture() -> dict[str, str]:
    network: dict[str, str] = {}
    for i in range(1, 16):
        next_url = f"http://example.com/page{i + 1}" if i < 15 else ""
        link_html = f'<a href="{next_url}">Next</a>' if next_url else ""
        network[f"http://example.com/page{i}"] = (
            f"<html><body><h1>Page {i}</h1>{link_html}</body></html>"
        )
    return network


@given(
    "a RecursiveUrlCrawler with max_depth 5 and max_pages_per_domain 3",
    target_fixture="limited_domain_crawler",
)
def limited_domain_crawler_fixture(domain_15_pages: dict[str, str]) -> RecursiveUrlCrawler:
    def mock_fetcher(url: str) -> SourceDocument | None:
        content = domain_15_pages.get(url)
        if content is None:
            return None
        return SourceDocument(url=url, title=url, content=content)

    return RecursiveUrlCrawler(max_pages_per_domain=3, max_depth=5, fetcher=mock_fetcher)


@when(
    'crawling starting from seed URL "http://example.com/page1"',
    target_fixture="limited_crawled_docs",
)
def crawl_limited_domain(limited_domain_crawler: RecursiveUrlCrawler) -> list[SourceDocument]:
    return limited_domain_crawler.crawl("http://example.com/page1")


@then('no more than 3 SourceDocument objects should be returned for "example.com"')
def verify_limited_domain_count(limited_crawled_docs: list[SourceDocument]) -> None:
    assert len(limited_crawled_docs) == 3
    urls = [doc.url for doc in limited_crawled_docs]
    assert urls == [
        "http://example.com/page1",
        "http://example.com/page2",
        "http://example.com/page3",
    ]


@given(
    "raw HTML content containing relative, fragment, and query parameter links",
    target_fixture="raw_links_html",
)
def raw_links_html_fixture() -> str:
    return """
    <html>
      <body>
        <a href="/about/">About Us</a>
        <a href="http://EXAMPLE.COM:80/docs/page1.html#section1">Page 1</a>
        <a href="http://example.com/search?b=2&a=1">Search</a>
        <a href="http://example.com/about">Duplicate About</a>
      </body>
    </html>
    """


@when(
    'normalizing and extracting embedded anchor links for base URL "http://EXAMPLE.com:80/docs/index.html"',
    target_fixture="extracted_urls",
)
def normalize_and_extract(raw_links_html: str) -> list[str]:
    return extract_anchor_links(raw_links_html, base_url="http://EXAMPLE.com:80/docs/index.html")


@then("all extracted URLs should be canonicalized and deduplicated")
def verify_extracted_urls(extracted_urls: list[str]) -> None:
    assert extracted_urls == [
        "http://example.com/about",
        "http://example.com/docs/page1.html",
        "http://example.com/search?a=1&b=2",
    ]


@given(
    "an attempt to initialize RecursiveUrlCrawler with invalid max_depth -1",
    target_fixture="invalid_init_fn",
)
def invalid_init_fixture() -> None:
    pass


@then("a ValidationError should be raised")
def verify_validation_error() -> None:
    with pytest.raises(ValidationError, match="max_depth must be non-negative"):
        RecursiveUrlCrawler(max_depth=-1)
