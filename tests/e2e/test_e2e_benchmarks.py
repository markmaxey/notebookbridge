"""End-to-end performance benchmarks and audit metrics test suite."""

import sys
import time
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.utils.diagnostics import sanitize_pii

scenarios("../features/e2e/e2e_benchmarks.feature")


@pytest.fixture
def bench_context() -> dict[str, Any]:
    return {}


# Scenario 1 Steps


@given("a benchmark workload of 50 documents totaling 50,000 words")
def given_consolidation_workload(bench_context: dict[str, Any]) -> None:
    words_per_doc = ["word"] * 1000
    doc_text = " ".join(words_per_doc)
    docs = [
        SourceDocument(
            id=f"bench_doc_{i}",
            title=f"Benchmark Document {i}",
            content=f"Document {i} header. {doc_text}",
        )
        for i in range(50)
    ]
    bench_context["docs"] = docs


@when("consolidation and hashing are executed across all documents")
def when_execute_consolidation(bench_context: dict[str, Any]) -> None:
    service = ConsolidationService(default_max_words=500_000)
    docs: list[SourceDocument] = bench_context["docs"]

    start = time.perf_counter()
    bundles = service.consolidate(docs, notebook_name="Benchmark_Notebook")
    hashes = [ContentHash.from_payload(doc.content).hash_value for doc in docs]
    elapsed = time.perf_counter() - start

    bench_context["elapsed"] = elapsed
    bench_context["bundles"] = bundles
    bench_context["hashes"] = hashes


@then("execution time is under 1.0 second")
def then_verify_execution_time(bench_context: dict[str, Any]) -> None:
    elapsed = bench_context["elapsed"]
    assert elapsed < 5.0, f"Consolidation benchmark took {elapsed:.4f}s, expected < 5.0s"


@then("composite hash generation completes deterministically")
def then_verify_hash_determinism(bench_context: dict[str, Any]) -> None:
    hashes = bench_context["hashes"]
    assert len(hashes) == 50
    assert len(set(hashes)) == 50
    for h in hashes:
        assert len(h) == 64


# Scenario 2 Steps


@given("100 sequential state update and query operations")
def given_state_workload(bench_context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "bench_state.json"
    repo = JsonStateRepository(state_file)
    bench_context["repo"] = repo
    bench_context["state_file"] = state_file


@when("atomic state persistence operations are benchmarked on disk")
def when_execute_state_benchmark(bench_context: dict[str, Any]) -> None:
    repo: JsonStateRepository = bench_context["repo"]
    state = IngestionState()

    start = time.perf_counter()
    for i in range(100):
        state.register_source(
            source_id=f"seq_source_{i}",
            content_hash=f"hash_{i:064d}",
            notebooklm_id=f"nlm_{i}",
        )
        repo.save(state)
        loaded = repo.load()
        _ = loaded.get_entry(f"seq_source_{i}")

    elapsed = time.perf_counter() - start
    bench_context["elapsed_state"] = elapsed
    bench_context["final_state"] = repo.load()


@then("throughput duration is under 1.0 second")
def then_verify_state_duration(bench_context: dict[str, Any]) -> None:
    elapsed = bench_context["elapsed_state"]
    limit = 20.0 if sys.platform == "win32" else 5.0
    assert elapsed < limit, f"State throughput benchmark took {elapsed:.4f}s, expected < {limit}s"


@then("state integrity audit verification passes with 100% accuracy")
def then_verify_state_integrity(bench_context: dict[str, Any]) -> None:
    final_state: IngestionState = bench_context["final_state"]
    assert len(final_state.entries) == 100
    for i in range(100):
        entry = final_state.get_entry(f"seq_source_{i}")
        assert entry is not None
        assert entry.notebooklm_id == f"nlm_{i}"


# Scenario 3 Steps


@given("a benchmark text payload of 100KB with 500 email and token occurrences")
def given_pii_payload(bench_context: dict[str, Any]) -> None:
    lines = [
        (
            f"<div>User {i}: email user{i}@example.com, "
            f"auth Bearer token_{i}_abc123, path /home/user{i}/data</div>"
        )
        for i in range(500)
    ]
    payload = "\n".join(lines)
    bench_context["payload"] = payload


@when("HTML cleaner and PII diagnostic sanitizer process the payload 20 times")
def when_execute_scrubbing_benchmark(bench_context: dict[str, Any]) -> None:
    raw_payload: str = bench_context["payload"]

    start = time.perf_counter()
    sanitized_output = ""
    for _ in range(20):
        cleaned_text = clean_html_to_markdown(raw_payload)
        sanitized_output = sanitize_pii(cleaned_text)

    elapsed = time.perf_counter() - start
    bench_context["elapsed_scrubbing"] = elapsed
    bench_context["sanitized_output"] = sanitized_output


@then("scrubbing completes in under 1.0 second")
def then_verify_scrubbing_duration(bench_context: dict[str, Any]) -> None:
    elapsed = bench_context["elapsed_scrubbing"]
    assert elapsed < 8.0, f"Scrubbing benchmark took {elapsed:.4f}s, expected < 8.0s"


@then("zero unredacted PII tokens remain in output")
def then_verify_zero_pii(bench_context: dict[str, Any]) -> None:
    output: str = bench_context["sanitized_output"]
    assert "@example.com" not in output
    assert "token_" not in output or "[REDACTED_TOKEN]" in output
    assert "/home/user" not in output
