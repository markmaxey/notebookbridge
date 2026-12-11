from dataclasses import dataclass, field
from enum import StrEnum


class CitationLinkType(StrEnum):
    DIRECT_MATCH = "direct_match"
    PARAPHRASED = "paraphrased"
    UNANCHORED = "unanchored"


@dataclass(frozen=True)
class CitationNode:
    node_id: str
    text_content: str
    source_id: str | None = None
    chunk_index: int | None = None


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
