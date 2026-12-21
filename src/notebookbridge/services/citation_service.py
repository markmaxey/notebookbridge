import logging
import unicodedata

from notebookbridge.domain.audio_studio import TranscriptSegment
from notebookbridge.domain.citation_lineage import (
    CitationEdge,
    CitationLinkType,
    CitationNode,
    SourceLineageGraph,
)
from notebookbridge.domain.models import SourceDocument

logger = logging.getLogger(__name__)

DIRECT_MATCH_THRESHOLD = 0.8


class CitationVerificationService:
    def compute_similarity(self, text_a: str, text_b: str) -> float:
        words_a = set(unicodedata.normalize("NFC", text_a).lower().split())
        words_b = set(unicodedata.normalize("NFC", text_b).lower().split())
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
                    if best_match_score >= DIRECT_MATCH_THRESHOLD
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
