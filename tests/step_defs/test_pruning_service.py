from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ContentLossBlockedError, ValidationError
from notebookbridge.domain.models import ConsolidatedSource, ContextMetadata, SourceDocument
from notebookbridge.services.pruning_service import (
    ContentLossAuditReport,
    SourcePruningEngine,
    parse_datetime,
)

scenarios("../features/pruning_service.feature")
scenarios("../features/56_pruning_content_loss_guardrail.feature")


@given(
    "a list of source documents with clean and blacklisted domains",
    target_fixture="domain_docs",
)
def domain_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc1",
            title="Clean Article",
            content="This is a valid clean document content with sufficient length.",
            url="https://trusted.com/article1",
        ),
        SourceDocument(
            id="doc2",
            title="Spam Article",
            content="This is a spam document content that should be pruned.",
            url="https://spam.com/article2",
        ),
        SourceDocument(
            id="doc3",
            title="Subdomain Spam Article",
            content="This is another spam document from a subdomain.",
            url="https://ads.spam.com/article3",
        ),
    ]


@when(
    'the SourcePruningEngine filters by metadata with domain blacklist "spam.com"',
    target_fixture="filtered_domain_docs",
)
def filter_domain_docs(domain_docs: list[SourceDocument]) -> list[SourceDocument]:
    engine = SourcePruningEngine(domain_blacklist=["spam.com"])
    return engine.filter_by_metadata(domain_docs)


@then("the blacklisted documents should be removed from the candidate list")
def verify_blacklisted_removed(filtered_domain_docs: list[SourceDocument]) -> None:
    assert len(filtered_domain_docs) == 1
    assert filtered_domain_docs[0].id == "doc1"


@given(
    "a list of source documents with various creation dates and word counts",
    target_fixture="dated_docs",
)
def dated_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_valid",
            title="Valid Date and Length",
            content="Word " * 20,
            metadata=ContextMetadata(created_at="2026-06-15T12:00:00Z"),
        ),
        SourceDocument(
            id="doc_old",
            title="Old Date Document",
            content="Word " * 20,
            metadata=ContextMetadata(created_at="2025-05-10T00:00:00Z"),
        ),
        SourceDocument(
            id="doc_future",
            title="Future Date Document",
            content="Word " * 20,
            metadata=ContextMetadata(created_at="2027-01-01T00:00:00Z"),
        ),
        SourceDocument(
            id="doc_short",
            title="Short Document",
            content="Too short",
            metadata=ContextMetadata(created_at="2026-07-01T00:00:00Z"),
        ),
        SourceDocument(
            id="doc_no_date",
            title="No Date Document",
            content="Word " * 20,
            metadata=ContextMetadata(created_at="1999-01-01T00:00:00Z"),
        ),
    ]


@when(
    'the SourcePruningEngine filters by metadata with date bounds from "2026-01-01" to '
    '"2026-12-31" and min word count 10',
    target_fixture="filtered_dated_docs",
)
def filter_dated_docs(dated_docs: list[SourceDocument]) -> list[SourceDocument]:
    engine = SourcePruningEngine(
        min_date="2026-01-01",
        max_date="2026-12-31",
        min_word_count=10,
    )
    return engine.filter_by_metadata(dated_docs)


@then("out of bounds and short documents should be filtered out")
def verify_dated_filtered(filtered_dated_docs: list[SourceDocument]) -> None:
    assert len(filtered_dated_docs) == 1
    assert filtered_dated_docs[0].id == "doc_valid"


@given(
    "a list of source documents containing promotional noise patterns",
    target_fixture="noisy_docs",
)
def noisy_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_noisy",
            title="Article with Ads",
            content=(
                "Valuable main content here.\n"
                "ADVERTISEMENT: Buy new shiny things now!\n"
                "More valuable main content."
            ),
            url="https://example.com/article",
        ),
    ]


@when(
    'the SourcePruningEngine scrubs noise patterns with pattern "ADVERTISEMENT:.*"',
    target_fixture="scrubbed_docs",
)
def scrub_noisy_docs(noisy_docs: list[SourceDocument]) -> list[SourceDocument]:
    engine = SourcePruningEngine(noise_patterns=[r"ADVERTISEMENT:.*"])
    return engine.scrub_patterns(noisy_docs)


@then("the advertisement text should be removed from the document content")
def verify_noise_scrubbed(scrubbed_docs: list[SourceDocument]) -> None:
    assert len(scrubbed_docs) == 1
    assert "ADVERTISEMENT" not in scrubbed_docs[0].content
    assert "Valuable main content here." in scrubbed_docs[0].content


@given(
    "a list of source documents with topic-specific content",
    target_fixture="topic_docs",
)
def topic_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_quantum",
            title="Quantum Computing Advances",
            content="Quantum computing qubits superposition entanglement algorithm technology.",
            url="https://tech.com/quantum",
        ),
        SourceDocument(
            id="doc_cooking",
            title="Italian Pasta Recipe",
            content="Boil water add salt pasta sauce parmesan cheese delicious dinner recipe.",
            url="https://recipes.com/pasta",
        ),
        SourceDocument(
            id="doc_empty",
            title="",
            content="",
            url="",
        ),
    ]


@when(
    (
        'the SourcePruningEngine filters by relevance for query "quantum computing" with minimum '
        "score 0.1"
    ),
    target_fixture="relevant_docs",
)
def filter_relevant_docs(topic_docs: list[SourceDocument]) -> list[SourceDocument]:
    engine = SourcePruningEngine(min_relevance_score=0.1)
    return engine.filter_by_relevance(topic_docs, query="quantum computing")


@then("irrelevant documents should be pruned")
def verify_relevance_pruned(relevant_docs: list[SourceDocument]) -> None:
    assert len(relevant_docs) == 1
    assert relevant_docs[0].id == "doc_quantum"


@given(
    "a raw list of mixed valid, blacklisted, and noisy source documents",
    target_fixture="mixed_docs",
)
def mixed_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_valid_1",
            title="Deep Learning Overview",
            content=(
                "Deep learning neural networks transformer models artificial intelligence.\n"
                "ADVERTISEMENT: Click here!"
            ),
            url="https://ai.org/dl",
            metadata=ContextMetadata(created_at="2026-03-01T00:00:00Z"),
        ),
        SourceDocument(
            id="doc_valid_2",
            title="Machine Learning Applications",
            content=(
                "Machine learning classification regression neural networks system performance.\n"
                "ADVERTISEMENT: Special offer!"
            ),
            url="https://ai.org/ml",
            metadata=ContextMetadata(created_at="2026-03-05T00:00:00Z"),
        ),
        SourceDocument(
            id="doc_blacklisted",
            title="Bad Site Content",
            content="Spam spam spam neural networks.",
            url="https://junk-domain.com/spam",
            metadata=ContextMetadata(created_at="2026-03-01T00:00:00Z"),
        ),
    ]


@when(
    (
        'the SourcePruningEngine executes prune and compact with notebook name "TechDigest" and '
        "max words 500"
    ),
    target_fixture="compacted_bundles",
)
def execute_prune_and_compact(mixed_docs: list[SourceDocument]) -> list[ConsolidatedSource]:
    engine = SourcePruningEngine(
        domain_blacklist=["junk-domain.com"],
        min_word_count=5,
        noise_patterns=[r"ADVERTISEMENT:.*"],
        min_relevance_score=0.05,
    )
    return engine.prune_and_compact(
        mixed_docs,
        notebook_name="TechDigest",
        max_words=500,
        query="neural networks",
    )


@then("remaining valid documents are compacted into consolidated source bundles")
def verify_compacted_bundles(compacted_bundles: list[ConsolidatedSource]) -> None:
    assert len(compacted_bundles) >= 1
    combined_content = "\n".join(b.content for b in compacted_bundles)
    assert "junk-domain.com" not in combined_content
    assert "ADVERTISEMENT" not in combined_content
    assert "Deep Learning Overview" in combined_content
    assert "Machine Learning Applications" in combined_content


@given("a document with high boilerplate text ratio", target_fixture="boilerplate_doc")
def boilerplate_doc_fixture() -> SourceDocument:
    return SourceDocument(
        id="bp1",
        title="Terms and Conditions Page",
        content=(
            "All rights reserved. Cookie policy applies. Terms of service apply. "
            "Privacy policy statement. Copyright 2026. Click here to agree. "
            "Subscribe to our newsletter today."
        ),
        url="https://legal.com/terms",
    )


@when(
    "the SourcePruningEngine is configured with max boilerplate ratio 0.1",
    target_fixture="filtered_bp",
)
def filter_bp_doc(boilerplate_doc: SourceDocument) -> list[SourceDocument]:
    engine = SourcePruningEngine(max_boilerplate_ratio=0.1)
    return engine.filter_by_metadata([boilerplate_doc])


@then("the document exceeding the boilerplate threshold is pruned")
def verify_bp_pruned(filtered_bp: list[SourceDocument]) -> None:
    assert len(filtered_bp) == 0


@given("invalid initialization parameters for SourcePruningEngine")
def invalid_params_fixture() -> None:
    pass


@when("initializing SourcePruningEngine with invalid bounds", target_fixture="error_container")
def init_invalid_engine() -> list[Exception]:
    errors: list[Exception] = []

    try:
        SourcePruningEngine(min_relevance_score=-0.5)
    except ValidationError as exc:
        errors.append(exc)

    try:
        SourcePruningEngine(min_relevance_score=1.5)
    except ValidationError as exc:
        errors.append(exc)

    try:
        SourcePruningEngine(min_word_count=-5)
    except ValidationError as exc:
        errors.append(exc)

    try:
        SourcePruningEngine(max_boilerplate_ratio=-0.1)
    except ValidationError as exc:
        errors.append(exc)

    try:
        SourcePruningEngine(max_boilerplate_ratio=1.2)
    except ValidationError as exc:
        errors.append(exc)

    return errors


@then("a ValidationError should be raised")
def verify_validation_errors(error_container: list[Exception]) -> None:
    assert len(error_container) == 5
    assert parse_datetime(None) is None
    assert parse_datetime("invalid-date") is None


# --- Feature 56: Content Loss Guardrail Step Definitions ---


@given(
    "a list of source documents containing unique named entities and non-redundant facts",
    target_fixture="guardrail_docs",
)
def guardrail_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_retained",
            title="Quantum Architecture Report",
            content="Quantum computing qubits superposition technology overview.",
            url="https://tech.org/q1",
        ),
        SourceDocument(
            id="doc_candidate",
            title="Project QuantumX Specification",
            content=(
                "Project QuantumX uses proprietary entanglement protocol details "
                "for QuantumX engine."
            ),
            url="https://cooking.org/pasta",
        ),
    ]


@when(
    "pruning content using the pruning service with content loss guardrail enabled",
    target_fixture="guardrail_result",
)
def execute_pruning_with_guardrail(
    guardrail_docs: list[SourceDocument],
) -> dict[str, object]:
    engine = SourcePruningEngine(min_relevance_score=0.5, enable_guardrail=True)
    result: dict[str, object] = {"exception": None, "retained": None, "report": None}
    try:
        retained, report = engine.prune_with_guardrail(
            guardrail_docs, query="Quantum computing", force_prune=False
        )
        result["retained"] = retained
        result["report"] = report
    except ContentLossBlockedError as exc:
        result["exception"] = exc
        result["report"] = exc.audit_report
    return result


@then("it should flag potential content loss and block pruning unless force-prune is set")
def verify_content_loss_blocked(guardrail_result: dict[str, object]) -> None:
    exc = guardrail_result["exception"]
    assert exc is not None
    assert isinstance(exc, ContentLossBlockedError)
    report = guardrail_result["report"]
    assert isinstance(report, ContentLossAuditReport)
    assert report.blocked_count >= 1
    assert any("QuantumX" in entity for res in report.results for entity in res.unique_entities)


@given(
    "a document flagged for potential content loss during pruning",
    target_fixture="force_prune_docs",
)
def force_prune_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_keep",
            title="Quantum Architecture Report",
            content="Quantum computing qubits superposition technology overview.",
            url="https://tech.org/q1",
        ),
        SourceDocument(
            id="doc_flagged",
            title="AlphaProtocol Whitepaper",
            content=(
                "AlphaProtocol architecture details and proprietary AlphaProtocol "
                "security algorithm."
            ),
            url="https://crypto.org/alpha",
        ),
    ]


@when(
    "executing pruning with the force-prune parameter set to true",
    target_fixture="force_prune_result",
)
def execute_force_prune(
    force_prune_docs: list[SourceDocument],
) -> tuple[list[SourceDocument], ContentLossAuditReport]:
    engine = SourcePruningEngine(min_relevance_score=0.5, enable_guardrail=True)
    return engine.prune_with_guardrail(
        force_prune_docs, query="Quantum computing", force_prune=True
    )


@then("it should proceed with pruning and log a diagnostic warning")
def verify_force_prune_proceeds(
    force_prune_result: tuple[list[SourceDocument], ContentLossAuditReport],
) -> None:
    retained_docs, report = force_prune_result
    assert len(retained_docs) == 1
    assert retained_docs[0].id == "doc_keep"
    assert report.bypassed_count >= 1
    summary = report.format_diagnostic_summary()
    assert "BYPASSED" in summary or "Bypassed Documents: 1" in summary


@given(
    "a pruning run where unique facts were preserved from deletion",
    target_fixture="audit_run_error",
)
def audit_run_error_fixture() -> ContentLossBlockedError:
    docs = guardrail_docs_fixture()
    engine = SourcePruningEngine(min_relevance_score=0.5, enable_guardrail=True)
    try:
        engine.prune_with_guardrail(docs, query="Quantum computing", force_prune=False)
    except ContentLossBlockedError as exc:
        return exc
    msg = "Expected ContentLossBlockedError was not raised"
    raise AssertionError(msg)


@when(
    "inspecting the pruning execution results",
    target_fixture="audit_summary_text",
)
def inspect_audit_results(audit_run_error: ContentLossBlockedError) -> str:
    report = audit_run_error.audit_report
    assert isinstance(report, ContentLossAuditReport)
    return report.format_diagnostic_summary()


@then("it should output a detailed content loss audit report")
def verify_audit_summary_output(audit_summary_text: str) -> None:
    assert "Content Loss Guardrail Audit Report" in audit_summary_text
    assert "Blocked Documents:" in audit_summary_text
    assert "Overall Retention Score:" in audit_summary_text
