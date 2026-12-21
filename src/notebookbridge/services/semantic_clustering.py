"""Semantic Topic Clustering Pipeline service."""

import math
import re
from collections import Counter
from collections.abc import Sequence

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument, TopicCluster

DEFAULT_STOP_WORDS: set[str] = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "aren't",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "can't",
    "cannot",
    "could",
    "couldn't",
    "did",
    "didn't",
    "do",
    "does",
    "doesn't",
    "doing",
    "don't",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "hadn't",
    "has",
    "hasn't",
    "have",
    "haven't",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "isn't",
    "it",
    "its",
    "itself",
    "just",
    "me",
    "more",
    "most",
    "mustn't",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "our",
    "ours",
    "ourselves",
    "out",
    "over",
    "own",
    "same",
    "shan't",
    "she",
    "should",
    "shouldn't",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "wasn't",
    "we",
    "were",
    "weren't",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "with",
    "won't",
    "would",
    "wouldn't",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
}

TOKEN_PATTERN = re.compile(r"\b[a-zA-Z0-9_]+\b")


def _validate_similarity_threshold(value: object) -> float:
    """Validate similarity_threshold is a finite real number (not bool) in [0.0, 1.0]."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        msg = f"similarity_threshold must be a real number in [0.0, 1.0], got {value!r}"
        raise ValidationError(msg)
    threshold = float(value)
    if not math.isfinite(threshold) or not (0.0 <= threshold <= 1.0):
        msg = f"similarity_threshold must be between 0.0 and 1.0, got {value}"
        raise ValidationError(msg)
    return threshold


class SemanticClusteringEngine:
    """Engine for computing TF-IDF similarity and clustering documents into topic sub-bundles."""

    def __init__(
        self,
        similarity_threshold: float = 0.3,
        stop_words: set[str] | None = None,
    ) -> None:
        """Initialize SemanticClusteringEngine.

        Args:
            similarity_threshold: Cosine similarity threshold for grouping documents (default: 0.3).
            stop_words: Optional custom stop words set to ignore during tokenization.
        """
        self.similarity_threshold = _validate_similarity_threshold(similarity_threshold)
        self.stop_words = stop_words if stop_words is not None else DEFAULT_STOP_WORDS

    def _tokenize_text(self, text: str) -> list[str]:
        """Extract lowercase tokens excluding stop words."""
        raw_tokens = TOKEN_PATTERN.findall(text.lower())
        return [t for t in raw_tokens if t not in self.stop_words and len(t) > 1]

    def _tokenize_doc(self, doc: SourceDocument) -> list[str]:
        """Extract tokens from document title and content."""
        text = f"{doc.title} {doc.title} {doc.content}" if doc.title else doc.content
        return self._tokenize_text(text)

    def compute_tf_idf_vectors(self, documents: Sequence[SourceDocument]) -> list[dict[str, float]]:
        """Compute normalized TF-IDF weight vectors for a sequence of documents."""
        if not documents:
            return []

        doc_tokens = [self._tokenize_doc(doc) for doc in documents]
        n_docs = len(documents)

        # Count document frequency for each term across corpus
        df: Counter[str] = Counter()
        for tokens in doc_tokens:
            unique_terms = set(tokens)
            for term in unique_terms:
                df[term] += 1

        # Smooth IDF formula: ln(N / df) + 1.0
        idf: dict[str, float] = {term: math.log(n_docs / count) + 1.0 for term, count in df.items()}

        # Calculate TF-IDF vectors
        vectors: list[dict[str, float]] = []
        for tokens in doc_tokens:
            if not tokens:
                vectors.append({})
                continue

            tf = Counter(tokens)
            vec: dict[str, float] = {}
            for term, count in tf.items():
                term_tf = 1.0 + math.log(count) if count > 0 else 0.0
                vec[term] = term_tf * idf[term]
            vectors.append(vec)

        return vectors

    def compute_cosine_similarity(self, vec1: dict[str, float], vec2: dict[str, float]) -> float:
        """Compute cosine similarity between two term weight vectors."""
        if not vec1 or not vec2:
            return 0.0

        common_terms = set(vec1.keys()) & set(vec2.keys())
        if not common_terms:
            return 0.0

        dot_product = sum(vec1[t] * vec2[t] for t in common_terms)
        norm1 = math.sqrt(sum(w * w for w in vec1.values()))
        norm2 = math.sqrt(sum(w * w for w in vec2.values()))

        if not math.isfinite(norm1) or not math.isfinite(norm2) or norm1 == 0.0 or norm2 == 0.0:
            return 0.0

        score = dot_product / (norm1 * norm2)
        if not math.isfinite(score):
            return 0.0
        return max(0.0, min(1.0, score))

    def compute_similarity(self, doc1: SourceDocument, doc2: SourceDocument) -> float:
        """Compute vector similarity between two individual SourceDocuments."""
        vectors = self.compute_tf_idf_vectors([doc1, doc2])
        return self.compute_cosine_similarity(vectors[0], vectors[1])

    def _generate_cluster_title(
        self, docs: Sequence[SourceDocument], vectors: Sequence[dict[str, float]]
    ) -> str:
        """Generate a descriptive title for a cluster of documents."""
        if not docs:
            return "Empty Cluster"

        if len(docs) == 1:
            if docs[0].title:
                return docs[0].title
            if docs[0].id:
                return f"Topic Cluster {docs[0].id}"

        # Aggregate TF-IDF terms across documents in the cluster
        aggregated_scores: dict[str, float] = {}
        for vec in vectors:
            for term, score in vec.items():
                aggregated_scores[term] = aggregated_scores.get(term, 0.0) + score

        sorted_terms = sorted(aggregated_scores.keys(), key=lambda t: (-aggregated_scores[t], t))
        top_terms = sorted_terms[:3]
        if top_terms:
            return ", ".join(term.title() for term in top_terms)

        # Fallback to titles of contained docs if present
        titles = [d.title for d in docs if d.title]
        if titles:
            return titles[0]

        return f"Cluster ({len(docs)} documents)"

    def _build_adjacency_graph(
        self, vectors: list[dict[str, float]], threshold: float
    ) -> list[list[int]]:
        """Build adjacency graph connecting document indices with similarity >= threshold."""
        n = len(vectors)
        adj: list[list[int]] = [[] for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                sim = self.compute_cosine_similarity(vectors[i], vectors[j])
                if sim >= threshold:
                    adj[i].append(j)
                    adj[j].append(i)
        return adj

    def _find_connected_components(self, adj: list[list[int]]) -> list[list[int]]:
        """Find connected components of document indices in the graph."""
        n = len(adj)
        visited = [False] * n
        components: list[list[int]] = []

        for i in range(n):
            if not visited[i]:
                component: list[int] = []
                queue = [i]
                visited[i] = True
                while queue:
                    curr = queue.pop(0)
                    component.append(curr)
                    for neighbor in adj[curr]:
                        if not visited[neighbor]:
                            visited[neighbor] = True
                            queue.append(neighbor)
                components.append(component)
        return components

    def cluster_documents(
        self,
        documents: Sequence[SourceDocument],
        similarity_threshold: float | None = None,
    ) -> list[TopicCluster]:
        """Group documents into topic cluster sub-bundles based on similarity threshold.

        Args:
            documents: Sequence of SourceDocument instances to cluster.
            similarity_threshold: Override similarity threshold for clustering.

        Returns:
            List of TopicCluster domain aggregate sub-bundles.
        """
        threshold = (
            _validate_similarity_threshold(similarity_threshold)
            if similarity_threshold is not None
            else self.similarity_threshold
        )

        if not documents:
            return []

        vectors = self.compute_tf_idf_vectors(documents)
        adj = self._build_adjacency_graph(vectors, threshold)
        components = self._find_connected_components(adj)

        # Build TopicCluster sub-bundles
        clusters: list[TopicCluster] = []
        for idx, comp_indices in enumerate(components, start=1):
            comp_docs = [documents[idx_doc] for idx_doc in comp_indices]
            comp_vectors = [vectors[idx_doc] for idx_doc in comp_indices]
            cluster_id = f"cluster_{idx}"
            title = self._generate_cluster_title(comp_docs, comp_vectors)
            clusters.append(
                TopicCluster(
                    cluster_id=cluster_id,
                    title=title,
                    documents=tuple(comp_docs),
                )
            )

        return clusters
