# Feature 14.3 Implementation Plan: Source Lineage & Citation Verification Graph

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement domain data structures and verification service to map Audio Overview transcript claims back to original source document chunks with confidence scoring and unanchored claim detection.

**Architecture:** Introduces `CitationNode`, `CitationEdge`, `CitationLinkType`, and `SourceLineageGraph` in [src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py) and `CitationVerificationService` in [src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py). Tested strictly via executable Gherkin BDD (`pytest-bdd`).

**Tech Stack:** Python 3.11+, `uv`, `pytest-bdd`, `ty check`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-10-feat14-3-citation-lineage-spec.md](../specs/2026-12-10-feat14-3-citation-lineage-spec.md)

## Global Constraints
- **Global BDD Standard:** Executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Python Toolchain:** Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- **Quality Gates:** Must pass `pytest`, `ty check`, and `ruff` checks without errors.

## Review Focus
1. **Confidence Score Bound**: Confidence scores must be bounded between `0.0` and `1.0`.
2. **Unanchored Detection**: Unmapped transcript nodes must be returned via `get_unanchored_nodes()`.

---

### Task 1: Domain Models & Citation Verification Service ([src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py), [src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py))

**Files:**
- Create: [src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py)
- Create: [src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py)
- Create: [tests/features/layer14_3_citation_lineage.feature](../../../tests/features/layer14_3_citation_lineage.feature)
- Create: [tests/step_defs/test_layer14_3_citation_lineage.py](../../../tests/step_defs/test_layer14_3_citation_lineage.py)

**Interfaces:**
- Produces: `CitationNode`, `CitationEdge`, `CitationLinkType`, `SourceLineageGraph`
- Produces: `CitationVerificationService.build_lineage_graph(transcript_segments, sources, min_confidence) -> SourceLineageGraph`

- [ ] **Step 1: Create the executable Gherkin feature file [tests/features/layer14_3_citation_lineage.feature](../../../tests/features/layer14_3_citation_lineage.feature)**

```gherkin
Feature: Feature 14.3 Source Lineage & Citation Verification Graph
  As a NotebookBridge user or automated pipeline
  I want to verify transcript claims against original source document lineage
  So that I can ensure Audio Overview statements are grounded in source content.

  Scenario: Verify audio transcript citations against source document lineage graph
    Given a downloaded audio transcript with claims for notebook "Bible Research"
    And canonical source documents stored in the notebook archive
    When the system builds the citation lineage graph for the transcript
    Then each transcript segment is mapped to one or more source document chunks
    And a confidence score between 0.0 and 1.0 is computed for each citation link
    And unanchored claims are flagged with an unanchored status warning
```

- [ ] **Step 2: Create failing `pytest-bdd` step definition test [tests/step_defs/test_layer14_3_citation_lineage.py](../../../tests/step_defs/test_layer14_3_citation_lineage.py)**

```python
from pytest_bdd import scenarios, given, when, then
import pytest

scenarios("../features/layer14_3_citation_lineage.feature")


@given(
    'a downloaded audio transcript with claims for notebook "Bible Research"',
    target_fixture="context",
)
def step_given_transcript():
    from notebooklm.domain.audio_studio import TranscriptSegment

    segments = [
        TranscriptSegment(
            "Host 1", 0.0, 5.0, "The kingdom of God is a central topic in scripture."
        ),
        TranscriptSegment("Host 2", 5.0, 10.0, "Quantum computers use qubits for computation."),
    ]
    return {"segments": segments}


@given("canonical source documents stored in the notebook archive")
def step_given_sources(context: dict):
    from notebooklm.domain.models import SourceDocument, ContextMetadata

    doc = SourceDocument(
        source_id="src-001",
        title="Kingdom Themes",
        content="The kingdom of God is discussed extensively throughout scripture.",
        metadata=ContextMetadata(source_url="https://example.com/kingdom"),
    )
    context["sources"] = [doc]


@when("the system builds the citation lineage graph for the transcript")
def step_when_build_graph(context: dict):
    from notebooklm.services.citation_service import CitationVerificationService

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
```

- [ ] **Step 3: Run pytest to verify it fails**

Run: `uv run pytest tests/step_defs/test_layer14_3_citation_lineage.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'notebooklm.domain.citation_lineage'`

- [ ] **Step 4: Implement [src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py)**

```python
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class CitationLinkType(str, Enum):
    DIRECT_MATCH = "direct_match"
    PARAPHRASED = "paraphrased"
    UNANCHORED = "unanchored"


@dataclass(frozen=True)
class CitationNode:
    node_id: str
    text_content: str
    source_id: Optional[str] = None
    chunk_index: Optional[int] = None


@dataclass(frozen=True)
class CitationEdge:
    transcript_node_id: str
    source_node_id: str
    link_type: CitationLinkType
    confidence_score: float  # Range: 0.0 to 1.0


@dataclass
class SourceLineageGraph:
    nodes: dict[str, CitationNode] = field(default_factory=dict)
    edges: list[CitationEdge] = field(default_factory=list)

    def add_node(self, node: CitationNode) -> None:
        self.nodes[node.node_id] = node

    def add_edge(self, edge: CitationEdge) -> None:
        self.edges.append(edge)

    def get_unanchored_nodes(self) -> list[CitationNode]:
        anchored_ids = {edge.transcript_node_id for edge in self.edges}
        return [
            node
            for node_id, node in self.nodes.items()
            if node_id.startswith("tx-") and node_id not in anchored_ids
        ]
```

- [ ] **Step 5: Implement [src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py)**

```python
import logging
from notebooklm.domain.audio_studio import TranscriptSegment
from notebooklm.domain.models import SourceDocument
from notebooklm.domain.citation_lineage import (
    SourceLineageGraph,
    CitationNode,
    CitationEdge,
    CitationLinkType,
)

logger = logging.getLogger(__name__)


class CitationVerificationService:
    def compute_similarity(self, text_a: str, text_b: str) -> float:
        words_a = set(text_a.lower().split())
        words_b = set(text_b.lower().split())
        if not words_a or not words_b:
            return 0.0
        intersection = words_a.intersection(words_b)
        union = words_a.union(words_b)
        return len(intersection) / len(union)

    def build_lineage_graph(
        self,
        transcript_segments: list[TranscriptSegment],
        sources: list[SourceDocument],
        min_confidence: float = 0.2,
    ) -> SourceLineageGraph:
        graph = SourceLineageGraph()

        # Add source nodes
        for src in sources:
            src_node_id = f"src-{src.source_id}"
            graph.add_node(
                CitationNode(
                    node_id=src_node_id,
                    text_content=src.content,
                    source_id=src.source_id,
                )
            )

        # Add transcript nodes and map edges
        for idx, seg in enumerate(transcript_segments):
            tx_node_id = f"tx-{idx}"
            graph.add_node(CitationNode(node_id=tx_node_id, text_content=seg.text))

            best_match_score = 0.0
            best_src_id = None

            for src in sources:
                score = self.compute_similarity(seg.text, src.content)
                if score > best_match_score:
                    best_match_score = score
                    best_src_id = f"src-{src.source_id}"

            if best_match_score >= min_confidence and best_src_id is not None:
                link_type = (
                    CitationLinkType.DIRECT_MATCH
                    if best_match_score > 0.8
                    else CitationLinkType.PARAPHRASED
                )
                graph.add_edge(
                    CitationEdge(
                        transcript_node_id=tx_node_id,
                        source_node_id=best_src_id,
                        link_type=link_type,
                        confidence_score=round(best_match_score, 2),
                    )
                )

        return graph
```

- [ ] **Step 6: Run verification gates**

Run:
```bash
uv run pytest tests/step_defs/test_layer14_3_citation_lineage.py -v
uv run ty check
uv run ruff check . && uv run ruff format --check .
```
Expected: PASS all gates.

- [ ] **Step 7: Commit**

```bash
git add src/notebooklm/domain/citation_lineage.py src/notebooklm/services/citation_service.py tests/features/layer14_3_citation_lineage.feature tests/step_defs/test_layer14_3_citation_lineage.py
git commit -m "feat(citation_lineage): implement CitationVerificationService and BDD tests for Feature 14.3"
```
