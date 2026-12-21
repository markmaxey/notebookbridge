"""BDD step definitions for Iteration 3 service invariants."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

if TYPE_CHECKING:
    from pathlib import Path

import httpx
import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.benchmarks import SystemBenchmarkRunner
from notebookbridge.services.ci_security_gate import CISecurityGate
from notebookbridge.services.cve_audit_service import CVEAuditService
from notebookbridge.services.metadata_audit import MetadataAuditService
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.parallel_extractor import ParallelExtractor
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncMappingLedger,
    make_bundle_key,
)

FEATURE = "../../features/processing_targets/iter3_services_invariants.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "Benchmark runner rejects empty endpoints list")
def test_benchmark_empty_endpoints() -> None:
    pass


@scenario(FEATURE, "Benchmark runner rejects non-positive iteration count")
def test_benchmark_non_positive_iterations() -> None:
    pass


@scenario(FEATURE, "Benchmark runner rejects empty payload list")
def test_benchmark_empty_payload_list() -> None:
    pass


@scenario(FEATURE, "Parallel extractor quarantines malformed URLs without aborting batch")
def test_parallel_extractor_quarantines_malformed_url() -> None:
    pass


@scenario(
    FEATURE,
    "Parallel extractor sorts unmatched document IDs after matched IDs in large batches",
)
def test_parallel_extractor_sort_sentinel_large_batch() -> None:
    pass


@scenario(FEATURE, "Resource recommender blocks blacklisted domain with port or userinfo")
def test_resource_recommender_blacklist_bypass() -> None:
    pass


@scenario(
    FEATURE,
    "Resource recommender ignores boolean relevance score and non-positive max_results",
)
def test_resource_recommender_bool_score_and_negative_max() -> None:
    pass


@scenario(FEATURE, "CI security gate treats string false remediation flags as unremediated")
def test_ci_security_gate_string_false_remediated() -> None:
    pass


@scenario(FEATURE, "CVE audit remediation deduplicates repeated package upgrades")
def test_cve_audit_deduplicates_package_upgrades() -> None:
    pass


@scenario(FEATURE, "AST security service detects os.chmod keyword mode 0o777")
def test_ast_detects_chmod_keyword_mode() -> None:
    pass


@scenario(FEATURE, "AST auto-fix does not inflate repaired_count when regex makes no change")
def test_ast_autofix_repaired_count_honest() -> None:
    pass


@scenario(
    FEATURE,
    "NotebookSyncCoordinator matches URL-encoded bundle keys in selective removal preview",
)
def test_sync_coordinator_quoted_bundle_key() -> None:
    pass


@scenario(
    FEATURE,
    "MetadataAuditService detects orphaned remote bundle with URL-encoded destination key",
)
def test_metadata_audit_quoted_bundle_key() -> None:
    pass


# --- Benchmarks steps ---


@given("a SystemBenchmarkRunner instance")
def given_benchmark_runner(ctx: dict[str, Any]) -> None:
    ctx["runner"] = SystemBenchmarkRunner()


@when("benchmarking REST endpoints with an empty endpoint list")
def when_benchmark_empty_endpoints(ctx: dict[str, Any]) -> None:
    client = MagicMock()
    try:
        ctx["runner"].benchmark_rest_endpoints(client, endpoint=[], iterations=1)
    except ValueError as exc:
        ctx["error"] = exc


@when(parsers.parse("benchmarking REST endpoints with {iterations:d} iterations"))
def when_benchmark_iterations(ctx: dict[str, Any], iterations: int) -> None:
    client = MagicMock()
    try:
        ctx["runner"].benchmark_rest_endpoints(client, endpoint="/ping", iterations=iterations)
    except ValueError as exc:
        ctx["error"] = exc


@when("benchmarking REST endpoints with an empty payload list")
def when_benchmark_empty_payloads(ctx: dict[str, Any]) -> None:
    client = MagicMock()
    try:
        ctx["runner"].benchmark_rest_endpoints(client, endpoint="/ping", payload=[], iterations=1)
    except ValueError as exc:
        ctx["error"] = exc


@then(parsers.parse('a ValueError is raised with message containing "{snippet}"'))
def then_value_error_contains(ctx: dict[str, Any], snippet: str) -> None:
    assert "error" in ctx
    assert isinstance(ctx["error"], ValueError)
    assert snippet in str(ctx["error"]).lower()


# --- ParallelExtractor steps ---


@given("a ParallelExtractor using thread pool")
def given_parallel_extractor(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = ParallelExtractor(max_workers=2, use_process_pool=False)


@when("fetching a batch containing a malformed URL and a valid URL")
def when_fetch_mixed_urls(ctx: dict[str, Any]) -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=f"ok:{request.url}")

    transport = httpx.MockTransport(_handler)

    async def _run() -> Any:
        async with httpx.AsyncClient(transport=transport) as client:
            return await ctx["extractor"].fetch_urls_async(
                urls=["not-a-valid-url", "https://example.com/good"],
                crawl_delays={},
                http_client=client,
            )

    ctx["batch_result"] = asyncio.run(_run())


@then("the malformed URL is quarantined and the valid URL succeeds")
def then_malformed_quarantined_valid_succeeds(ctx: dict[str, Any]) -> None:
    result = ctx["batch_result"]
    assert result.success_count == 1
    assert result.failure_count == 1
    assert result.quarantined_errors[0]["item_id"] == "not-a-valid-url"
    assert result.successful_documents[0].url == "https://example.com/good"


def _sort_test_parser(payload: dict[str, Any]) -> SourceDocument:
    pid = str(payload["id"])
    doc_id = "unmatched_id" if pid == "item_0000" else pid
    return SourceDocument(
        id=doc_id,
        title=doc_id,
        content="body",
        url="",
        metadata=ContextMetadata(source_url="", title=doc_id, file_format="text/plain"),
    )


@when("processing a batch of 1005 payloads where an item produces an unmatched ID")
def when_process_large_batch(ctx: dict[str, Any]) -> None:
    payloads = [{"id": f"item_{i:04d}", "content": "body"} for i in range(1005)]
    ctx["batch_result"] = ctx["extractor"].process_batch(payloads, parser_func=_sort_test_parser)


@then("the unmatched document appears last in the ordered results")
def then_unmatched_is_last(ctx: dict[str, Any]) -> None:
    docs = ctx["batch_result"].successful_documents
    assert len(docs) == 1005
    assert docs[-1].id == "unmatched_id"


# --- ResourceRecommendationEngine steps ---


@given(parsers.parse('a ResourceRecommendationEngine with blacklist "{domain}"'))
def given_recommender_with_blacklist(ctx: dict[str, Any], domain: str) -> None:
    candidates = [
        {
            "url": f"https://{domain}:443/article",
            "title": "Port bypass",
            "snippet": "quantum computing",
            "relevance_score": 0.95,
        },
        {
            "url": f"https://trusted@{domain}/article",
            "title": "Userinfo bypass",
            "snippet": "quantum computing",
            "relevance_score": 0.95,
        },
        {
            "url": f"https://sub.{domain}:8443/article",
            "title": "Subdomain port bypass",
            "snippet": "quantum computing",
            "relevance_score": 0.95,
        },
        {
            "url": "https://clean.example.org/quantum",
            "title": "Clean article",
            "snippet": "quantum computing",
            "relevance_score": 0.90,
        },
    ]
    ctx["engine"] = ResourceRecommendationEngine(
        domain_blacklist=[domain],
        search_adapter=lambda _q: candidates,
    )


@when("recommending resources containing port and userinfo bypass URLs")
def when_recommend_bypass_urls(ctx: dict[str, Any]) -> None:
    ctx["recs"] = ctx["engine"].recommend_resources("quantum", "quantum computing")


@then("none of the blacklisted bypass URLs are returned")
def then_no_bypass_urls(ctx: dict[str, Any]) -> None:
    urls = [r.url for r in ctx["recs"]]
    assert urls == ["https://clean.example.org/quantum"]


@given("a ResourceRecommendationEngine with default policy")
def given_recommender_default(ctx: dict[str, Any]) -> None:
    candidates = [
        {
            "url": "https://example.org/bool-score",
            "title": "Unrelated title",
            "snippet": "nothing matching",
            "relevance_score": True,
        }
    ]
    ctx["engine"] = ResourceRecommendationEngine(search_adapter=lambda _q: candidates)


@when("recommending a candidate with boolean relevance_score True and max_results -1")
def when_recommend_bool_and_negative(ctx: dict[str, Any]) -> None:
    ctx["neg_recs"] = ctx["engine"].recommend_resources("quantum", "qubits", max_results=-1)


@then("the recommendation list is empty")
def then_rec_list_empty(ctx: dict[str, Any]) -> None:
    assert ctx["neg_recs"] == []


@then("when recommending with max_results 5 the boolean score is not auto-approved from True")
def then_bool_score_not_auto_approved(ctx: dict[str, Any]) -> None:
    recs = ctx["engine"].recommend_resources("quantum", "qubits", max_results=5)
    assert recs == []


# --- CISecurityGate steps ---


@given(parsers.parse('a CISecurityGate with max allowed severity "{severity}"'))
def given_ci_gate(ctx: dict[str, Any], severity: str) -> None:
    ctx["gate"] = CISecurityGate(max_allowed_severity=severity)


@when('evaluating a HIGH vulnerability with remediated set to string "false"')
def when_eval_string_false(ctx: dict[str, Any]) -> None:
    vulns = [
        {
            "cve_id": "CVE-2026-0001",
            "package": "requests",
            "severity": "HIGH",
            "remediated": "false",
            "details": "still open",
        }
    ]
    ctx["ci_report"] = ctx["gate"].evaluate_vulnerabilities(vulns)


@then("the CI security gate fails with exit code 1")
def then_ci_gate_fails(ctx: dict[str, Any]) -> None:
    report = ctx["ci_report"]
    assert report.passed is False
    assert report.exit_code == 1
    assert report.metrics["unremediated_high_cve_count"] == 1


# --- CVEAuditService steps ---


@given(parsers.parse('a CVEAuditService reporting multiple CVEs for the same package "{pkg}"'))
def given_cve_service_dups(ctx: dict[str, Any], pkg: str) -> None:
    calls: list[str] = []
    ctx["upgrade_calls"] = calls

    def _upgrader(name: str) -> bool:
        calls.append(name)
        return True

    ctx["cve_service"] = CVEAuditService(
        mock_vulnerabilities=[
            {"name": pkg, "id": "CVE-2026-1001"},
            {"name": pkg, "id": "CVE-2026-1002"},
            {"name": pkg, "id": "CVE-2026-1003"},
        ],
        quality_gate_runner=lambda _gate: True,
        lock_upgrader=_upgrader,
    )


@when("running audit and remediation")
def when_run_cve_remediation(ctx: dict[str, Any]) -> None:
    ctx["cve_result"] = ctx["cve_service"].run_audit_and_remediation()


@then(parsers.parse('"{pkg}" is upgraded exactly once'))
def then_pkg_upgraded_once(ctx: dict[str, Any], pkg: str) -> None:
    assert ctx["upgrade_calls"] == [pkg]
    assert ctx["cve_result"].upgraded_packages == [pkg]


# --- ASTSecurityService steps ---


@given("an ASTSecurityService instance")
def given_ast_service(ctx: dict[str, Any]) -> None:
    ctx["ast_service"] = ASTSecurityService()


@when("analyzing code calling os.chmod with keyword mode 0o777")
def when_analyze_chmod_kw(ctx: dict[str, Any]) -> None:
    code = "import os\nos.chmod('data.txt', mode=0o777)\n"
    ctx["ast_report"] = ctx["ast_service"].analyze_code(code)


@then("an S108 high-severity finding is reported")
def then_s108_high_reported(ctx: dict[str, Any]) -> None:
    report = ctx["ast_report"]
    assert report.has_high_severity is True
    assert any(f.rule_id == "S108" and f.severity == "high" for f in report.findings)


@when("auto-fixing tempfile.mktemp with a keyword argument")
def when_autofix_mktemp_kw(ctx: dict[str, Any]) -> None:
    code = "import tempfile\np = tempfile.mktemp(suffix='.txt')\n"
    _, report = ctx["ast_service"].auto_fix_code(code)
    ctx["ast_report"] = report


@then("repaired_count is 0")
def then_repaired_count_zero(ctx: dict[str, Any]) -> None:
    assert ctx["ast_report"].repaired_count == 0


# --- URL-encoded ledger bundle key steps ---


@given(parsers.parse('a NotebookSyncCoordinator with a URL-encoded bundle key for "{slug}"'))
def given_sync_coordinator_quoted_key(ctx: dict[str, Any], slug: str) -> None:
    ledger = SyncMappingLedger()
    bkey = make_bundle_key("notebooklm", slug, "bundle_1")
    ledger.bundles[bkey] = BundleManifest(
        bundle_id="bundle_1",
        generation=1,
        remote_source_id="remote-123",
        member_source_ids=["doc-a"],
        member_content_hashes={"doc-a": "abc"},
        word_count=10,
    )
    ledger_service = MagicMock()
    ledger_service.load_ledger.return_value = ledger
    library_service = MagicMock()
    ctx["coordinator"] = NotebookSyncCoordinator(
        library_service=library_service,
        ledger_service=ledger_service,
    )


@when(parsers.parse('previewing selective removal for source "{src}" in notebook "{slug}"'))
def when_preview_selective_removal(
    ctx: dict[str, Any], src: str, slug: str, tmp_path: Path
) -> None:
    ctx["preview"] = ctx["coordinator"].preview_selective_removal(
        notebook_slug=slug,
        source_ids=[src],
        workspace_dir=tmp_path,
        target_type="notebooklm",
    )


@then("the standalone remote source ID is identified for removal")
def then_standalone_remote_found(ctx: dict[str, Any]) -> None:
    assert ctx["preview"].standalone_remote_ids == ["remote-123"]


@given("a MetadataAuditService and a ledger with a URL-encoded orphaned bundle key")
def given_metadata_audit_quoted_key(ctx: dict[str, Any]) -> None:
    ledger = SyncMappingLedger()
    bkey = make_bundle_key("notebooklm", "team/alpha notes", "bundle_orphan")
    ledger.bundles[bkey] = BundleManifest(
        bundle_id="bundle_orphan",
        generation=1,
        remote_source_id="remote-orphan",
        member_source_ids=["gone-doc"],
        member_content_hashes={"gone-doc": "deadbeef"},
        word_count=10,
    )
    ctx["audit_service"] = MetadataAuditService()
    ctx["audit_ledger"] = ledger


@when(parsers.parse('auditing an empty document list for destination "{dest}"'))
def when_audit_empty_docs(ctx: dict[str, Any], dest: str) -> None:
    ctx["audit_report"] = ctx["audit_service"].audit(
        docs=[],
        ledger=ctx["audit_ledger"],
        target_type="notebooklm",
        target_destination_id=dest,
    )


@then("an orphaned ledger.remote_source_id warning is reported")
def then_orphaned_warning_reported(ctx: dict[str, Any]) -> None:
    issues = ctx["audit_report"].issues
    assert any(
        i.field_name == "ledger.remote_source_id" and i.actual_value == "remote-orphan"
        for i in issues
    )
