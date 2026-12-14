# EGM Technical Design Spec: Feature 14.3 Source Lineage & Citation Verification Graph

**Capability 14:** Audio Overview & Multimodal Studio Generation
**Feature 14.3:** Source Lineage & Citation Verification Graph
**Date:** 2026-12-10
**Status:** Approved

---

## 1. Requirements Alignment & Acceptance Criteria

### Parent Capability Acceptance Criteria (AC)
> *Users and background processes can programmatically trigger, customize, generate, download, and archive NotebookLM Audio Overviews and podcast studio transcripts with zero-PII source citation lineage and local audio asset backups.*

### Feature 14.3 Acceptance Criteria (AC)
> *Maps audio/transcript claims back to original ingested source document segments for citation verification, computing confidence scores and detecting unanchored claims.*

---

## 2. Executable Gherkin Feature Definition

**File:** [tests/features/layer14_3_citation_lineage.feature](../../../tests/features/layer14_3_citation_lineage.feature)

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

---

## 3. Architecture & Module Design (`modern-python`)

### 3.1 Domain Models ([src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py))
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

### 3.2 Citation Service ([src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py))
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

---

## 4. Pre-Mortem Hardening & Security Safeguards
1. **Fuzzy Similarity Confidence**: Word intersection similarity algorithm calculates continuous confidence scores between `0.0` and `1.0`.
2. **Cycle Detection**: Linear graph structure (`transcript` $\rightarrow$ `source`) avoids cyclic edge creation.
3. **Unanchored Claim Warning**: Segments with similarity scores below `min_confidence` are flagged as unanchored.

---

## 5. Verification & Quality Gates
- **Gherkin BDD Test Suite**: `uv run pytest tests/step_defs/test_layer14_3_citation_lineage.py`
- **Strict Type Checking**: `uv run ty check`
- **Code Style & Formatting**: `uv run ruff check . && uv run ruff format --check .`
