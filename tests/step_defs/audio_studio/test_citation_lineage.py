from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.audio_studio import TranscriptSegment
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.citation_service import CitationVerificationService

scenarios("../../features/audio_studio/citation_lineage.feature")


@given(
    'a downloaded audio transcript with claims for notebook "Bible Research"',
    target_fixture="context",
)
def step_given_transcript():
    segments = [
        TranscriptSegment(
            "Host 1",
            0.0,
            5.0,
            "The kingdom of God is a central topic in scripture.",
        ),
        TranscriptSegment("Host 2", 5.0, 10.0, "Quantum computers use qubits for computation."),
    ]
    return {"segments": segments}


@given("canonical source documents stored in the notebook archive")
def step_given_sources(context: dict):
    doc = SourceDocument(
        source_id="src-001",
        title="Kingdom Themes",
        content="The kingdom of God is discussed extensively throughout scripture.",
        metadata=ContextMetadata(source_url="https://example.com/kingdom"),
    )
    context["sources"] = [doc]


@when("the system builds the citation lineage graph for the transcript")
def step_when_build_graph(context: dict):
    service = CitationVerificationService()
    context["graph"] = service.build_lineage_graph(context["segments"], context["sources"])


@then("each transcript segment is mapped to one or more source document chunks")
def step_then_mapped(context: dict):
    assert len(context["graph"].edges) >= 1


@then("a confidence score between 0.0 and 1.0 is computed for each citation link")
def step_then_confidence_score(context: dict):
    for edge in context["graph"].edges:
        assert 0.0 <= edge.confidence_score <= 1.0


@then("unanchored claims are flagged with an unanchored status warning")
def step_then_unanchored(context: dict):
    unanchored = context["graph"].get_unanchored_nodes()
    assert len(unanchored) == 1
    assert "Quantum" in unanchored[0].text_content
