"""BDD step definitions for Feature 56: Pruning Content Loss Guardrail."""

from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.exceptions import ContentLossBlockedError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.pruning_service import ContentLossAuditReport, SourcePruningEngine

scenarios("../../features/processing_targets/pruning_content_loss_guardrail.feature")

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
