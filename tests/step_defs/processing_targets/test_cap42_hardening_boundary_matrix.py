"""pytest-bdd step definitions for cap42_hardening_boundary_matrix.feature."""

from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.web_dashboard import create_app
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.policy import EthicalCrawlingPolicy

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/processing_targets/cap42_hardening_boundary_matrix.feature"


class _FakeClock:
    """Deterministic monotonic clock for rate-limit boundary tests."""

    def __init__(self, start: float = 100.0) -> None:
        self.now = start
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    def wait(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


class _FakePage:
    """Minimal page double supporting DynamicWebScraper navigation without Playwright."""

    def __init__(self) -> None:
        self.visited: list[str] = []

    def goto(self, url: str) -> None:
        self.visited.append(url)

    def content(self) -> str:
        return "<html><body><p>ok</p></body></html>"

    def title(self) -> str:
        return "Fake Page"


class _StubDelayPolicy(EthicalCrawlingPolicy):
    """Policy returning an arbitrary configured crawl-delay value (including malformed)."""

    def __init__(self, delay_value: Any) -> None:
        super().__init__(default_delay_seconds=0.0)
        self._delay_value = delay_value

    def get_crawl_delay(self, url: str) -> Any:  # noqa: ARG002
        return self._delay_value


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared BDD scenario context."""
    return {}


# ---------------------------------------------------------------------------
# Scenario registrations (1:1 with Gherkin scenarios)
# ---------------------------------------------------------------------------


@scenario(FEATURE_FILE, "Zero and negative crawl-delay values do not invoke the waiter")
def test_zero_and_negative_crawl_delay_values_do_not_invoke_waiter() -> None:
    """Verify non-positive crawl delays never wait."""


@scenario(
    FEATURE_FILE,
    "Malformed crawl-delay values fail safe without crashing or blocking indefinitely",
)
def test_malformed_crawl_delay_values_fail_safe() -> None:
    """Verify malformed crawl delays never raise TypeError or wait infinitely."""


@scenario(
    FEATURE_FILE,
    "Very large finite crawl-delay waits exact remaining duration via injected clock",
)
def test_very_large_finite_crawl_delay_waits_exact_remaining_duration() -> None:
    """Verify large finite crawl delays compute exact remaining wait without real sleep."""


@scenario(
    FEATURE_FILE,
    "Multi-domain rate-limit isolation is case-insensitive and independent per host",
)
def test_multi_domain_rate_limit_isolation_case_insensitive() -> None:
    """Verify per-domain rate limits are isolated and case-insensitive."""


@scenario(
    FEATURE_FILE,
    "Exact boundary packing accounts for formatted header and separator words",
)
def test_exact_boundary_packing_header_and_separator_words() -> None:
    """Verify exact bundle boundary packing includes header and separator word counts."""


@scenario(
    FEATURE_FILE,
    "Single document pushed over limit only by header overhead emits a WARNING log",
)
def test_single_document_header_overflow_emits_warning() -> None:
    """Verify WARNING emitted when header pushes a document 1 word over limit."""


@scenario(
    FEATURE_FILE,
    "Oversized document between normal documents isolates cleanly without merging neighbors",
)
def test_oversized_document_between_normal_documents_isolates_cleanly() -> None:
    """Verify oversized document splits preceding and following normal documents."""


@scenario(
    FEATURE_FILE,
    "Empty and whitespace-only documents pack deterministically and retain source_ids",
)
def test_empty_and_whitespace_only_documents_pack_deterministically() -> None:
    """Verify empty list and blank documents are handled cleanly."""


@scenario(
    FEATURE_FILE,
    "Default convert_wikilinks skips prose false positives and preserves existing wikilinks",
)
def test_default_convert_wikilinks_skips_prose_false_positives() -> None:
    """Verify default convert_wikilinks ignores non-chapter/section prose."""


@scenario(
    FEATURE_FILE,
    "Explicit auto_link_phrases links capitalized references without double-wrapping wikilinks",
)
def test_explicit_auto_link_phrases_links_capitalized_references() -> None:
    """Verify auto_link_phrases opt-in links capitalized refs without double brackets."""


@scenario(
    FEATURE_FILE,
    "Watchlist webhook fields persist across reloads without leaking raw secrets to JSON or logs",
)
def test_watchlist_webhook_fields_persist_without_secret_leaks() -> None:
    """Verify webhook_url/ref persist and raw webhook_secret never hits disk or logs."""


@scenario(FEATURE_FILE, "Corrupted watchlist JSON shapes raise StateError")
def test_corrupted_watchlist_json_shapes_raise_state_error() -> None:
    """Verify non-object root and non-list entries raise StateError."""


@scenario(
    FEATURE_FILE,
    "Dashboard emit-event-form handles malformed JSON, array payloads, errors,"
    " and safe DOM rendering",
)
def test_dashboard_emit_event_form_hardening() -> None:
    """Verify client-side sanitization, error handling, and array guard in dashboard JS."""


@scenario(
    FEATURE_FILE,
    "Emit event API serves XSS strings as JSON and rejects invalid event types or array payloads",
)
def test_emit_event_api_sanitization_and_validation() -> None:
    """Verify API returns JSON for XSS strings and 422 for bad event_type/payload."""


# ---------------------------------------------------------------------------
# TD-006: DynamicWebScraper steps
# ---------------------------------------------------------------------------


@given(
    "a DynamicWebScraper with an injected clock and waiter and a policy returning"
    " delay values 0.0, -1.0, and -100.0"
)
def given_scraper_non_positive_delays(context: dict[str, Any]) -> None:
    context["delays"] = [0.0, -1.0, -100.0]


@when("consecutive scrapes execute against the same domain for each non-positive delay")
def when_scrape_non_positive_delays(context: dict[str, Any]) -> None:
    waits_by_delay: dict[float, list[float]] = {}
    for delay in context["delays"]:
        clock = _FakeClock()
        page = _FakePage()
        scraper = DynamicWebScraper(
            policy=_StubDelayPolicy(delay),
            page_factory=lambda p=page: p,
            clock=clock,
            waiter=clock.wait,
        )
        scraper.scrape_url("https://example.com/page-1")
        scraper.scrape_url("https://example.com/page-2")
        assert len(page.visited) == 2
        waits_by_delay[delay] = list(clock.waits)
    context["waits_by_delay"] = waits_by_delay


@then("the waiter is never invoked and every scrape completes")
def then_waiter_never_invoked(context: dict[str, Any]) -> None:
    for delay, waits in context["waits_by_delay"].items():
        assert waits == [], f"Expected no waits for delay={delay!r}, got {waits}"


@given(
    "a DynamicWebScraper with an injected clock and waiter and a policy returning malformed delays"
)
def given_scraper_malformed_delays(context: dict[str, Any]) -> None:
    context["malformed_delays"] = [
        "not-a-number",
        None,
        True,
        float("nan"),
        float("inf"),
        float("-inf"),
    ]


@when("scrape_url executes twice against the same domain for each malformed delay value")
def when_scrape_malformed_delays(context: dict[str, Any]) -> None:
    results: list[tuple[Any, list[float], str | None]] = []
    for delay in context["malformed_delays"]:
        clock = _FakeClock()
        page = _FakePage()
        scraper = DynamicWebScraper(
            policy=_StubDelayPolicy(delay),
            page_factory=lambda p=page: p,
            clock=clock,
            waiter=clock.wait,
        )
        error: str | None = None
        try:
            scraper.scrape_url("https://malformed.example.com/1")
            scraper.scrape_url("https://malformed.example.com/2")
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        results.append((delay, list(clock.waits), error))
    context["malformed_results"] = results


@then("every scrape completes safely without calling the waiter with invalid or infinite durations")
def then_malformed_delays_fail_safe(context: dict[str, Any]) -> None:
    for delay, waits, error in context["malformed_results"]:
        assert error is None, f"Malformed delay={delay!r} raised {error}"
        assert waits == [], f"Malformed delay={delay!r} invoked waiter with {waits}"


@given(
    "a DynamicWebScraper configured with a crawl delay of 86400.0 seconds and an"
    " injected clock and waiter"
)
def given_scraper_large_delay(context: dict[str, Any]) -> None:
    clock = _FakeClock(start=1000.0)
    page = _FakePage()
    context["clock"] = clock
    context["scraper"] = DynamicWebScraper(
        policy=EthicalCrawlingPolicy(default_delay_seconds=86400.0),
        page_factory=lambda: page,
        clock=clock,
        waiter=clock.wait,
    )


@when(
    "scrape_url runs twice 10.0 seconds apart and a third time 86400.0 seconds"
    " later on the same domain"
)
def when_scrape_large_delay(context: dict[str, Any]) -> None:
    clock: _FakeClock = context["clock"]
    scraper: DynamicWebScraper = context["scraper"]
    scraper.scrape_url("https://huge.example.com/1")
    clock.now += 10.0
    scraper.scrape_url("https://huge.example.com/2")
    clock.now += 86400.0
    scraper.scrape_url("https://huge.example.com/3")


@then("the waiter is called once with exactly 86390.0 seconds")
def then_waiter_called_with_exact_large_delay(context: dict[str, Any]) -> None:
    clock: _FakeClock = context["clock"]
    assert clock.waits == [pytest.approx(86390.0)]


@given(
    "a DynamicWebScraper configured with a crawl delay of 2.0 seconds and an"
    " injected clock and waiter"
)
def given_scraper_two_second_delay(context: dict[str, Any]) -> None:
    clock = _FakeClock(start=50.0)
    page = _FakePage()
    context["clock"] = clock
    context["scraper"] = DynamicWebScraper(
        policy=EthicalCrawlingPolicy(default_delay_seconds=2.0),
        page_factory=lambda: page,
        clock=clock,
        waiter=clock.wait,
    )


@when(
    "scrapes hit Alpha.Example.COM, beta.example.com, alpha.example.com, and"
    " BETA.EXAMPLE.COM sequentially"
)
def when_scrape_multiple_domains(context: dict[str, Any]) -> None:
    clock: _FakeClock = context["clock"]
    scraper: DynamicWebScraper = context["scraper"]
    wait_snapshots: list[int] = []

    scraper.scrape_url("https://Alpha.Example.COM/a")
    wait_snapshots.append(len(clock.waits))

    # Immediate cross-domain scrape should NOT wait
    scraper.scrape_url("https://beta.example.com/b")
    wait_snapshots.append(len(clock.waits))

    # 0.5s later, same domain alpha (lowercase) should wait 1.5s
    clock.now += 0.5
    scraper.scrape_url("https://alpha.example.com/c")
    wait_snapshots.append(len(clock.waits))

    # At this moment, beta's last request was at t=50.0, clock.now is 52.0 (after 0.5 + 1.5)
    # Advance to confirm exact 0 remaining wait for beta (52.0 - 50.0 == 2.0)
    scraper.scrape_url("https://BETA.EXAMPLE.COM/d")
    wait_snapshots.append(len(clock.waits))

    # Immediate second hit on BETA should wait full 2.0s
    scraper.scrape_url("https://beta.example.com/e")
    wait_snapshots.append(len(clock.waits))

    context["wait_snapshots"] = wait_snapshots


@then("cross-domain scrapes do not wait while same-domain scrapes wait the exact remaining delay")
def then_multi_domain_isolation_verified(context: dict[str, Any]) -> None:
    clock: _FakeClock = context["clock"]
    assert context["wait_snapshots"] == [0, 0, 1, 1, 2]
    assert clock.waits == [pytest.approx(1.5), pytest.approx(2.0)]


# ---------------------------------------------------------------------------
# TD-009 & TD-010: BundleOptimizer steps
# ---------------------------------------------------------------------------


def _make_doc(doc_id: str, title: str, words: int, url: str = "") -> SourceDocument:
    body = " ".join(f"w{i}" for i in range(words))
    return SourceDocument(
        id=doc_id,
        title=title,
        content=body,
        metadata=ContextMetadata(source_url=url, title=title),
    )


def _formatted_word_count(doc: SourceDocument) -> int:
    formatted = f"# {doc.title}\nSource URL: {doc.url or 'N/A'}\n\n{doc.content}"
    return len(formatted.split())


@given("two SourceDocument items with known formatted header and body word counts")
def given_two_docs_known_words(context: dict[str, Any]) -> None:
    optimizer = BundleOptimizer()
    d1 = _make_doc("d1", "One", 10, url="https://example.com/1")
    d2 = _make_doc("d2", "Two", 12, url="https://example.com/2")
    k = _formatted_word_count(d1)
    m = _formatted_word_count(d2)
    context["optimizer"] = optimizer
    context["docs"] = [d1, d2]
    context["k"] = k
    context["m"] = m


@when("BundleOptimizer packs them at exact total, total minus one, and single-document limits")
def when_pack_at_exact_boundaries(context: dict[str, Any]) -> None:
    opt: BundleOptimizer = context["optimizer"]
    docs: list[SourceDocument] = context["docs"]
    k: int = context["k"]
    m: int = context["m"]
    context["exact_fit"] = opt.create_optimal_bundles(docs, max_words_per_bundle=k + 1 + m)
    context["minus_one"] = opt.create_optimal_bundles(docs, max_words_per_bundle=k + m)
    context["single_max"] = opt.create_optimal_bundles(docs, max_words_per_bundle=max(k, m))


@then(
    "total fits in one bundle while total minus one and single-document limits"
    " split into two bundles"
)
def then_exact_boundary_splits(context: dict[str, Any]) -> None:
    assert len(context["exact_fit"]) == 1
    expected_total = context["k"] + 1 + context["m"]
    assert len(context["exact_fit"][0].content.split()) == expected_total
    assert len(context["minus_one"]) == 2
    assert len(context["single_max"]) == 2


@given(
    "a SourceDocument whose body fits under max_words_per_bundle but whose"
    " formatted entry exceeds it by 1 word"
)
def given_header_overflow_doc(context: dict[str, Any]) -> None:
    opt = BundleOptimizer()
    overflow_doc = _make_doc("src_header_overflow", "Title", 10)
    exact_doc = _make_doc("src_exact_fit", "Title", 9)
    formatted_words = _formatted_word_count(overflow_doc)
    limit = formatted_words - 1
    assert len(overflow_doc.content.split()) < limit
    assert _formatted_word_count(exact_doc) == limit
    context["optimizer"] = opt
    context["overflow_doc"] = overflow_doc
    context["exact_doc"] = exact_doc
    context["limit"] = limit
    context["formatted_words"] = formatted_words


@when(
    "BundleOptimizer.create_optimal_bundles packs the document and an exact-fit sibling separately"
)
def when_pack_header_overflow_and_exact(
    context: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    opt: BundleOptimizer = context["optimizer"]
    limit: int = context["limit"]
    with caplog.at_level(logging.WARNING, logger="notebookbridge.services.bundle_optimizer"):
        context["overflow_bundles"] = opt.create_optimal_bundles(
            [context["overflow_doc"]], max_words_per_bundle=limit
        )
        context["overflow_logs"] = [r.getMessage() for r in caplog.records]
        caplog.clear()
        context["exact_bundles"] = opt.create_optimal_bundles(
            [context["exact_doc"]], max_words_per_bundle=limit
        )
        context["exact_logs"] = [r.getMessage() for r in caplog.records]


@then(
    "only the header-overflow document emits a WARNING log containing its source_id and word counts"
)
def then_only_overflow_warns(context: dict[str, Any]) -> None:
    assert len(context["overflow_bundles"]) == 1
    assert len(context["exact_bundles"]) == 1
    assert len(context["overflow_logs"]) == 1
    msg = context["overflow_logs"][0]
    assert "src_header_overflow" in msg
    assert str(context["formatted_words"]) in msg
    assert str(context["limit"]) in msg
    assert context["exact_logs"] == []


@given("small, oversized, and small SourceDocument items in sequence")
def given_small_oversized_small(context: dict[str, Any]) -> None:
    context["optimizer"] = BundleOptimizer()
    context["docs"] = [
        _make_doc("small_a", "A", 3),
        _make_doc("oversize_mid", "Mid", 30),
        _make_doc("small_b", "B", 3),
    ]
    context["limit"] = 15


@when("BundleOptimizer.create_optimal_bundles packs the sequence")
def when_pack_sequence(context: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    opt: BundleOptimizer = context["optimizer"]
    with caplog.at_level(logging.WARNING, logger="notebookbridge.services.bundle_optimizer"):
        context["bundles"] = opt.create_optimal_bundles(
            context["docs"], max_words_per_bundle=context["limit"]
        )
    context["warnings"] = [r.getMessage() for r in caplog.records]


@then("three separate bundles are created with only the oversized document logged as a warning")
def then_three_bundles_one_warning(context: dict[str, Any]) -> None:
    bundles = context["bundles"]
    assert len(bundles) == 3
    assert bundles[0].source_ids == ("small_a",)
    assert bundles[1].source_ids == ("oversize_mid",)
    assert bundles[2].source_ids == ("small_b",)
    assert len(context["warnings"]) == 1
    assert "oversize_mid" in context["warnings"][0]


@given("an empty document list and a pair of empty and whitespace-only SourceDocument items")
def given_empty_and_whitespace_docs(context: dict[str, Any]) -> None:
    context["optimizer"] = BundleOptimizer()
    context["blank_docs"] = [
        SourceDocument(
            id="doc_empty",
            title="Empty",
            content="",
            metadata=ContextMetadata(source_url="", title="Empty"),
        ),
        SourceDocument(
            id="doc_ws",
            title="Whitespace",
            content="   \n\t  ",
            metadata=ContextMetadata(source_url="", title="Whitespace"),
        ),
    ]


@when("BundleOptimizer.create_optimal_bundles processes both inputs")
def when_pack_empty_and_whitespace(context: dict[str, Any]) -> None:
    opt: BundleOptimizer = context["optimizer"]
    context["empty_result"] = opt.create_optimal_bundles([], max_words_per_bundle=100)
    context["blank_result"] = opt.create_optimal_bundles(
        context["blank_docs"], max_words_per_bundle=100
    )


@then(
    "the empty list yields zero bundles and the blank documents retain both source_ids and headers"
)
def then_empty_and_blank_verified(context: dict[str, Any]) -> None:
    assert context["empty_result"] == []
    assert len(context["blank_result"]) == 1
    bundle = context["blank_result"][0]
    assert bundle.source_ids == ("doc_empty", "doc_ws")
    assert "# Empty" in bundle.content
    assert "# Whitespace" in bundle.content


# ---------------------------------------------------------------------------
# TD-025: ObsidianExporter convert_wikilinks steps
# ---------------------------------------------------------------------------


@given("an ObsidianExporter with default phrase auto-linking disabled")
def given_obsidian_exporter(context: dict[str, Any]) -> None:
    from notebookbridge.extractors.obsidian import ObsidianExporter

    context["exporter"] = ObsidianExporter()


@when(
    'convert_wikilinks processes prose with "See also", "See section 2",'
    ' "See Appendix A", "See [[Existing Note]]", "See Chapter 3", and "See Section 4"'
)
def when_convert_wikilinks_default(context: dict[str, Any]) -> None:
    sample = (
        "See also the introduction. See section 2 for basics. "
        "See Appendix A for details. See [[Existing Note]] now. "
        "See Chapter 3 and See Section 4."
    )
    context["sample"] = sample
    context["converted"] = context["exporter"].convert_wikilinks(sample)


@then(
    "prose false positives and existing wikilinks are untouched while"
    " Chapter 3 and Section 4 become wikilinks"
)
def then_default_wikilinks_precise(context: dict[str, Any]) -> None:
    out: str = context["converted"]
    assert "See also the introduction." in out
    assert "See section 2 for basics." in out
    assert "See Appendix A for details." in out
    assert "See [[Existing Note]] now." in out
    assert "[[[[Existing Note]]]]" not in out
    assert "See [[Chapter 3]]" in out
    assert "See [[Section 4]]" in out


@when("convert_wikilinks runs with auto_link_phrases enabled on mixed prose and wikilinks")
def when_convert_wikilinks_opt_in(context: dict[str, Any]) -> None:
    sample = (
        "See also the introduction. See section 2 for basics. "
        "See Appendix A for details. See [[Existing Note]] now."
    )
    context["converted"] = context["exporter"].convert_wikilinks(sample, auto_link_phrases=True)


@then(
    "capitalized references become wikilinks while lowercase prose and"
    " existing wikilinks remain intact"
)
def then_opt_in_wikilinks_precise(context: dict[str, Any]) -> None:
    out: str = context["converted"]
    assert "See [[Appendix A]]" in out
    assert "See also the introduction." in out
    assert "See section 2 for basics." in out
    assert "See [[Existing Note]] now." in out
    assert "[[[[Existing Note]]]]" not in out


# ---------------------------------------------------------------------------
# TD-026: Watchlist webhook persistence & secret hygiene steps
# ---------------------------------------------------------------------------


@given(
    "a GuiWorkspaceState registering a watchlist entry with webhook_url,"
    " webhook_secret_ref, and webhook_secret"
)
def given_watchlist_webhook_registration(
    context: dict[str, Any], tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    secret_val = "raw-super-secret-value-td026"  # noqa: S105  # pragma: allowlist secret
    webhook_url = "https://hooks.example.org/cap42"
    secret_ref = "keyring://nb/hooks/cap42"  # noqa: S105  # pragma: allowlist secret

    with caplog.at_level(logging.DEBUG):
        state = GuiWorkspaceState(state_dir=tmp_path)
        state.register_watchlist_entry(
            target_uri="https://example.org/feed.xml",
            title="Cap42 Feed",
            entry_id="wl_td026",
            webhook_url=webhook_url,
            webhook_secret=secret_val,
            webhook_secret_ref=secret_ref,
        )
    context["state"] = state
    context["state_dir"] = tmp_path
    context["secret_val"] = secret_val
    context["webhook_url"] = webhook_url
    context["secret_ref"] = secret_ref
    context["reg_logs"] = [r.getMessage() for r in caplog.records]


@when("state is reloaded both in place and in a fresh GuiWorkspaceState instance")
def when_reload_watchlist_both_modes(
    context: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    state: GuiWorkspaceState = context["state"]
    state_dir: Path = context["state_dir"]

    with caplog.at_level(logging.DEBUG):
        state.sync_state_dir(state_dir)
        fresh = GuiWorkspaceState(state_dir=state_dir)
        fresh.sync_state_dir(state_dir)

    context["in_place_entry"] = next(
        e for e in state.watchlist_entries if e["entry_id"] == "wl_td026"
    )
    context["fresh_entry"] = next(e for e in fresh.watchlist_entries if e["entry_id"] == "wl_td026")
    context["reload_logs"] = [r.getMessage() for r in caplog.records]


@then(
    "webhook_url and webhook_secret_ref persist while raw webhook_secret never"
    " appears in watchlist.json or logs"
)
def then_webhook_persists_without_leak(context: dict[str, Any]) -> None:
    in_place = context["in_place_entry"]
    fresh = context["fresh_entry"]
    assert in_place["webhook_url"] == context["webhook_url"]
    assert in_place["webhook_secret_ref"] == context["secret_ref"]
    assert in_place["webhook_secret"] == context["secret_val"]

    assert fresh["webhook_url"] == context["webhook_url"]
    assert fresh["webhook_secret_ref"] == context["secret_ref"]
    assert fresh["webhook_secret"] == ""

    raw_json = (context["state_dir"] / "watchlist.json").read_text(encoding="utf-8")
    assert context["secret_val"] not in raw_json
    parsed = json.loads(raw_json)
    assert all("webhook_secret" not in entry for entry in parsed["entries"])

    for msg in context["reg_logs"] + context["reload_logs"]:
        assert context["secret_val"] not in msg


@given("watchlist.json files containing a non-object root array and a non-list entries string")
def given_corrupted_watchlist_files(context: dict[str, Any], tmp_path: Path) -> None:
    root_array = tmp_path / "root_array" / "watchlist.json"
    root_array.parent.mkdir(parents=True, exist_ok=True)
    root_array.write_text('["unexpected"]', encoding="utf-8")

    bad_entries = tmp_path / "bad_entries" / "watchlist.json"
    bad_entries.parent.mkdir(parents=True, exist_ok=True)
    bad_entries.write_text('{"entries": "not-a-list"}', encoding="utf-8")

    context["corrupted_paths"] = [root_array, bad_entries]


@when("AtomicWatchlistRepository.load_entries reads each file")
def when_load_corrupted_watchlists(context: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for path in context["corrupted_paths"]:
        repo = AtomicWatchlistRepository(file_path=path)
        try:
            repo.load_entries()
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    context["load_errors"] = errors


@then("a StateError is raised for each corrupted file")
def then_state_error_raised_for_each(context: dict[str, Any]) -> None:
    for path, err in zip(context["corrupted_paths"], context["load_errors"], strict=True):
        assert isinstance(err, StateError), f"Expected StateError for {path}, got {err!r}"


# ---------------------------------------------------------------------------
# TD-011: WebDashboard #emit-event-form & API sanitization steps
# ---------------------------------------------------------------------------


@given("the Web Dashboard HTML served by GET /")
def given_dashboard_html_get(context: dict[str, Any]) -> None:
    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    context["html"] = response.text


@when("the #emit-event-form submit handler and event renderer are inspected")
def when_inspect_emit_handler_and_renderer(context: dict[str, Any]) -> None:
    html_text: str = context["html"]
    match = re.search(
        r'emitForm\.addEventListener\("submit",\s*async function \(e\)\s*\{(.*?)\n {12}\}\);',
        html_text,
        re.DOTALL,
    )
    assert match is not None
    context["handler_body"] = match.group(1)


@then(
    "JSON parse errors fall back safely, array payloads are wrapped as objects,"
    " fetch errors are caught, and textContent prevents innerHTML XSS"
)
def then_dashboard_js_hardened(context: dict[str, Any]) -> None:
    html_text: str = context["html"]
    handler_body: str = context["handler_body"]
    assert "innerHTML" not in html_text
    assert "li.textContent" in html_text
    assert "emitFeedbackEl.textContent" in handler_body
    assert "JSON.parse(rawPayload)" in handler_body
    assert "payloadObj = { message: rawPayload };" in handler_body
    assert "!Array.isArray(parsed)" in handler_body
    assert "catch (_err)" in handler_body
    assert "Publish failed" in handler_body


@given("a FastAPI TestClient for the Web Dashboard application")
def given_dashboard_test_client(context: dict[str, Any]) -> None:
    context["client"] = TestClient(create_app())


@when(
    "POST /api/v1/events/emit receives XSS strings, a JSON array payload,"
    " and blank event_type values"
)
def when_post_edge_event_payloads(context: dict[str, Any]) -> None:
    client: TestClient = context["client"]
    context["xss_resp"] = client.post(
        "/api/v1/events/emit",
        json={
            "event_type": "<script>alert(1)</script>",
            "payload": {"html": "<img src=x onerror=alert(1)>"},
        },
    )
    context["array_resp"] = client.post(
        "/api/v1/events/emit",
        json={"event_type": "manual_ping", "payload": [1, 2, 3]},
    )
    context["empty_type_resp"] = client.post(
        "/api/v1/events/emit",
        json={"event_type": "", "payload": {}},
    )
    context["ws_type_resp"] = client.post(
        "/api/v1/events/emit",
        json={"event_type": "   ", "payload": {}},
    )


@then(
    "XSS strings return as application/json and array payloads or blank"
    " event_type values return HTTP 422"
)
def then_api_sanitization_and_validation(context: dict[str, Any]) -> None:
    xss_resp = context["xss_resp"]
    assert xss_resp.status_code == 200
    assert xss_resp.headers["content-type"].startswith("application/json")
    assert xss_resp.json()["event_type"] == "<script>alert(1)</script>"

    assert context["array_resp"].status_code == 422
    assert context["empty_type_resp"].status_code == 422
    assert context["ws_type_resp"].status_code == 422
