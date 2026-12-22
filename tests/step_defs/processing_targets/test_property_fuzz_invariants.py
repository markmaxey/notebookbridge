"""Property-based fuzzing BDD step definitions for pure transforms and redaction."""

from typing import Any

import pytest
import yaml
from hypothesis import given as hy_given
from hypothesis import settings
from hypothesis import strategies as st
from pytest_bdd import given, scenarios, then

from notebookbridge.domain.models import SourceDocument
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.utils.diagnostics import sanitize_pii

scenarios("../../features/processing_targets/property_fuzz_invariants.feature")

_FUZZ_SETTINGS = settings(max_examples=200, deadline=None, database=None, derandomize=True)


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("the HTML cleaner fuzzing harness")
def given_html_cleaner_harness(ctx: dict[str, Any]) -> None:
    ctx["cleaner"] = clean_html_to_markdown
    ctx["rss"] = discover_rss_feeds


@then("clean_html_to_markdown never crashes or leaks script tags for arbitrary HTML")
def then_html_cleaner_invariants(ctx: dict[str, Any]) -> None:
    cleaner = ctx["cleaner"]

    @hy_given(
        raw=st.one_of(
            st.text(max_size=250),
            st.text(alphabet=st.characters(blacklist_categories=()), max_size=80),
            st.builds(lambda n: "<div>" * n + "ok" + "</div>" * n, st.integers(0, 150)),
            st.builds(
                lambda inner: f"<html><body><script>{inner}</script><p>safe</p></body></html>",
                st.text(alphabet="abcdefghij0123456789 \n;()={}", max_size=60),
            ),
            st.builds(
                lambda inner: f"<SCRIPT type='text/javascript'>{inner}</SCRIPT><p>safe</p>",
                st.text(alphabet="abcdefghij0123456789 ", max_size=40),
            ),
        )
    )
    @_FUZZ_SETTINGS
    def check_html(raw: str) -> None:
        out = cleaner(raw)
        assert isinstance(out, str)
        assert "<script" not in out.lower()

    check_html()
    assert cleaner("<script\x00>alert(1)</script><p>ok</p>") == "ok"


@then("discover_rss_feeds never crashes on malformed feed URLs or base URLs")
def then_rss_invariants(ctx: dict[str, Any]) -> None:
    rss = ctx["rss"]

    @hy_given(
        href=st.text(max_size=60),
        base_url=st.text(max_size=60),
        rel=st.sampled_from(["alternate", "alternate stylesheet", "ALTERNATE"]),
        ltype=st.sampled_from(["application/rss+xml", "application/atom+xml", "text/xml"]),
    )
    @_FUZZ_SETTINGS
    def check_rss(href: str, base_url: str, rel: str, ltype: str) -> None:
        html = f'<html><head><link rel="{rel}" type="{ltype}" href="{href}"></head></html>'
        feeds = rss(html, base_url=base_url)
        assert isinstance(feeds, list)

    check_rss()
    assert (
        rss(
            '<link rel="alternate" type="application/rss+xml" href="http://[invalid">',
            base_url="https://example.com",
        )
        == []
    )
    assert (
        rss(
            '<link rel="alternate" type="application/rss+xml" href="/feed.xml">',
            base_url="http://[invalid",
        )
        == []
    )


@given("the Obsidian exporter fuzzing harness")
def given_obsidian_harness(ctx: dict[str, Any]) -> None:
    ctx["exporter"] = ObsidianExporter()


@then("convert_wikilinks never collides with placeholders or double-wraps existing wikilinks")
def then_obsidian_wikilinks_invariants(ctx: dict[str, Any]) -> None:
    exporter: ObsidianExporter = ctx["exporter"]

    @hy_given(
        text=st.text(max_size=200),
        auto_link=st.booleans(),
    )
    @_FUZZ_SETTINGS
    def check_wikilinks(text: str, auto_link: bool) -> None:  # noqa: FBT001
        out = exporter.convert_wikilinks(text, auto_link_phrases=auto_link)
        assert isinstance(out, str)
        twice = exporter.convert_wikilinks(out, auto_link_phrases=auto_link)
        assert twice == out

    check_wikilinks()
    assert exporter.convert_wikilinks("`secret` and \x00CODE0\x00") == "`secret` and \x00CODE0\x00"
    assert (
        exporter.convert_wikilinks("`secret` and \x00NB_CODE_0\x00")
        == "`secret` and \x00NB_CODE_0\x00"
    )
    assert exporter.convert_wikilinks("[[Alpha > Beta]]") == "[[Alpha > Beta]]"
    assert exporter.convert_wikilinks("![[Alpha > Beta]]") == "![[Alpha > Beta]]"


@then("format_front_matter always emits round-trippable YAML for arbitrary titles and content")
def then_obsidian_front_matter_invariants(ctx: dict[str, Any]) -> None:
    exporter: ObsidianExporter = ctx["exporter"]

    @hy_given(
        title=st.text(max_size=100),
        content=st.text(max_size=200),
    )
    @_FUZZ_SETTINGS
    def check_front_matter(title: str, content: str) -> None:
        doc = SourceDocument(id="d1", title=title, content=content)
        fm = exporter.format_front_matter(doc)
        assert fm.startswith("---\n")
        assert fm.endswith("---\n")
        parsed = yaml.safe_load(fm[4:-4])
        assert parsed["title"] == title

    check_front_matter()


@given("the BundleOptimizer fuzzing harness")
def given_bundle_optimizer_harness(ctx: dict[str, Any]) -> None:
    ctx["optimizer"] = BundleOptimizer()


@then(
    "create_optimal_bundles preserves every document id and honors budget limits when documents fit"
)
def then_bundle_optimizer_invariants(ctx: dict[str, Any]) -> None:
    optimizer: BundleOptimizer = ctx["optimizer"]

    @hy_given(
        docs=st.lists(
            st.builds(
                lambda i, t, c, u: SourceDocument(id=f"d{i}", title=t, content=c, url=u),
                i=st.integers(0, 100),
                t=st.text(max_size=40),
                c=st.text(max_size=160),
                u=st.text(max_size=40),
            ),
            max_size=12,
        ),
        limit=st.integers(1, 80),
    )
    @_FUZZ_SETTINGS
    def check_bundle(docs: list[SourceDocument], limit: int) -> None:
        bundles = optimizer.create_optimal_bundles(docs, max_words_per_bundle=limit)
        if not docs:
            assert bundles == []
            return
        all_ids = [sid for bundle in bundles for sid in bundle.source_ids]
        assert all_ids == [d.source_id for d in docs]
        for bundle in bundles:
            if len(bundle.source_ids) > 1:
                assert bundle.word_count <= limit

    check_bundle()


@given("the RedundancyPruningService fuzzing harness")
def given_redundancy_pruning_harness(ctx: dict[str, Any]) -> None:
    ctx["service"] = RedundancyPruningService()


@then("compute_doc_similarity is symmetric and bounded between 0.0 and 1.0")
def then_similarity_invariants(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["service"]

    @hy_given(
        c1=st.text(max_size=200),
        c2=st.text(max_size=200),
    )
    @_FUZZ_SETTINGS
    def check_sim(c1: str, c2: str) -> None:
        d1 = SourceDocument(id="d1", title="d1", content=c1)
        d2 = SourceDocument(id="d2", title="d2", content=c2)
        s12 = service.compute_doc_similarity(d1, d2)
        s21 = service.compute_doc_similarity(d2, d1)
        assert 0.0 <= s12 <= 1.0
        assert s12 == s21

    check_sim()


@then(
    "prune_near_duplicates never crashes and retains at least one"
    " representative per duplicate group"
)
def then_prune_near_dups_invariants(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["service"]

    @hy_given(
        texts=st.lists(st.text(max_size=100), max_size=10),
        threshold=st.floats(min_value=0.01, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    @_FUZZ_SETTINGS
    def check_prune(texts: list[str], threshold: float) -> None:
        docs = [SourceDocument(id=f"d{i}", title=f"d{i}", content=t) for i, t in enumerate(texts)]
        retained = service.prune_near_duplicates(docs, max_similarity=threshold)
        if docs:
            assert len(retained) >= 1
        assert len(retained) <= len(docs)

    check_prune()


@then("deduplicate_paragraphs preserves distinct punctuation and symbol paragraphs")
def then_dedup_paragraphs_invariants(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["service"]

    punct_doc = SourceDocument(
        id="punct",
        title="punct",
        content="--- --- --- ---\n\n*** *** *** ***\n\n--- --- --- ---",
    )
    deduped_punct = service.deduplicate_paragraphs(punct_doc)
    assert deduped_punct.content == "--- --- --- ---\n\n*** *** *** ***"

    emoji_doc = SourceDocument(
        id="emoji",
        title="emoji",
        content="😀 🎉 🚀 ✨\n\n🔥 ⚡ 🌟 💎\n\n😀 🎉 🚀 ✨",
    )
    deduped_emoji = service.deduplicate_paragraphs(emoji_doc)
    assert deduped_emoji.content == "😀 🎉 🚀 ✨\n\n🔥 ⚡ 🌟 💎"

    cross_docs = service.deduplicate_paragraphs_across_documents(
        [
            SourceDocument(id="a", title="a", content="--- --- --- ---"),
            SourceDocument(id="b", title="b", content="*** *** *** ***"),
            SourceDocument(id="c", title="c", content="--- --- --- ---"),
        ]
    )
    assert cross_docs[0].content == "--- --- --- ---"
    assert cross_docs[1].content == "*** *** *** ***"
    assert cross_docs[2].content == ""


@given("the diagnostic PII redaction fuzzing harness")
def given_diagnostics_harness(ctx: dict[str, Any]) -> None:
    ctx["sanitize"] = sanitize_pii


_SECRET_TEMPLATES: dict[str, str] = {
    "bearer": "Authorization: Bearer {secret}",
    "bearer_urlencoded": "Authorization: Bearer {secret}%2Bxyz%3D",
    "query_token": "https://example.com/api?token={secret}&ok=1",
    "query_api_key": "https://example.com/api?api_key={secret}&ok=1",  # pragma: allowlist secret
    "json_plain": '{{"api_key": "{secret}"}}',
    "json_escaped": '{{"api_key": "pre\\"{secret}"}}',  # pragma: allowlist secret
    "url_userinfo": "https://user:{secret}@example.com/path",
    "url_userinfo_at_localhost": "https://user:a@{secret}@localhost/path",
    "pem_rsa": (
        "-----BEGIN RSA PRIVATE KEY-----\n{secret}\n"  # pragma: allowlist secret
        "-----END RSA PRIVATE KEY-----"
    ),
    "pem_ec": (
        "-----BEGIN EC PRIVATE KEY-----\n{secret}\n"  # pragma: allowlist secret
        "-----END EC PRIVATE KEY-----"
    ),
    "pem_generic": (
        "-----BEGIN PRIVATE KEY-----\n{secret}\n"  # pragma: allowlist secret
        "-----END PRIVATE KEY-----"
    ),
    "multiline_quoted": 'secret="line1\n{secret}\nline3"',  # pragma: allowlist secret
    "non_ascii_around": "café api_key={secret} naïve",
}


@then(
    "sanitize_pii redacts generated secrets across varied formats without leaking"
    " or losing idempotency"
)
def then_diagnostics_invariants(ctx: dict[str, Any]) -> None:
    sanitize = ctx["sanitize"]

    @hy_given(
        secret=st.text(
            alphabet=st.characters(
                whitelist_categories=("L", "N"), min_codepoint=48, max_codepoint=122
            ),
            min_size=12,
            max_size=32,
        ),
        fmt=st.sampled_from(list(_SECRET_TEMPLATES)),
    )
    @_FUZZ_SETTINGS
    def check_diag(secret: str, fmt: str) -> None:
        sample = _SECRET_TEMPLATES[fmt].format(secret=secret)
        redacted = sanitize(sample)
        assert isinstance(redacted, str)
        assert secret not in redacted
        assert sanitize(redacted) == redacted

    check_diag()
