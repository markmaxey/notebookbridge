from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import SourceDocument, TopicCluster
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine

scenarios("../../features/processing_targets/semantic_clustering.feature")


@given(
    "a list of documents about Python programming and software engineering",
    target_fixture="python_docs",
)
def python_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="py_1",
            title="Python Functions Guide",
            content="Python programming language functions code syntax development software.",
        ),
        SourceDocument(
            id="py_2",
            title="Python Classes Tutorial",
            content="Python programming language classes code syntax development software.",
        ),
        SourceDocument(
            id="py_3",
            title="Software Engineering Python",
            content="Python programming language practices code syntax development software.",
        ),
    ]


@when(
    "the SemanticClusteringEngine clusters the documents with threshold 0.3",
    target_fixture="python_clusters",
)
def cluster_python_docs(python_docs: list[SourceDocument]) -> list[TopicCluster]:
    engine = SemanticClusteringEngine(similarity_threshold=0.3)
    return engine.cluster_documents(python_docs)


@then("all related Python documents should be grouped into a single TopicCluster sub-bundle")
def verify_single_python_cluster(python_clusters: list[TopicCluster]) -> None:
    assert len(python_clusters) == 1
    assert python_clusters[0].document_count == 3
    assert "py_1" in python_clusters[0].source_ids
    assert "py_2" in python_clusters[0].source_ids
    assert "py_3" in python_clusters[0].source_ids


@given(
    "a document about Python web development and a document about Italian baking recipes",
    target_fixture="distinct_docs",
)
def distinct_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="tech_1",
            title="Python Web Development",
            content=(
                "Python Django FastAPI web backend server HTTP requests routes REST API database."
            ),
        ),
        SourceDocument(
            id="food_1",
            title="Italian Baking Recipes",
            content=(
                "Flour yeast dough oven baking pizza crust sourdough fermentation olive oil "
                "bread recipe."
            ),
        ),
    ]


@when(
    "the SemanticClusteringEngine clusters the documents with default threshold 0.3",
    target_fixture="distinct_clusters",
)
def cluster_distinct_docs(distinct_docs: list[SourceDocument]) -> list[TopicCluster]:
    engine = SemanticClusteringEngine(similarity_threshold=0.3)
    return engine.cluster_documents(distinct_docs)


@then("the documents should be split into 2 distinct TopicClusters")
def verify_distinct_clusters(distinct_clusters: list[TopicCluster]) -> None:
    assert len(distinct_clusters) == 2
    assert distinct_clusters[0].document_count == 1
    assert distinct_clusters[1].document_count == 1


@given(
    "a set of documents with mild topical overlap",
    target_fixture="overlapping_docs",
)
def overlapping_docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            id="doc_a",
            title="Data Science Python",
            content="Python pandas data analysis data science visualization metrics.",
        ),
        SourceDocument(
            id="doc_b",
            title="Web Backend Server",
            content="Web server HTTP backend infrastructure deployment Docker Kubernetes cloud.",
        ),
    ]


@when(
    "the SemanticClusteringEngine clusters the documents with a high threshold of 0.8",
    target_fixture="strict_clusters",
)
def cluster_strict_docs(overlapping_docs: list[SourceDocument]) -> list[TopicCluster]:
    engine = SemanticClusteringEngine(similarity_threshold=0.8)
    return engine.cluster_documents(overlapping_docs)


@then("the documents should be split into multiple smaller TopicClusters")
def verify_strict_clusters(strict_clusters: list[TopicCluster]) -> None:
    assert len(strict_clusters) == 2


@given("an empty list of source documents for clustering", target_fixture="empty_docs")
def empty_docs_fixture() -> list[SourceDocument]:
    return []


@when(
    "the SemanticClusteringEngine clusters the empty list",
    target_fixture="empty_clusters",
)
def cluster_empty_docs(empty_docs: list[SourceDocument]) -> list[TopicCluster]:
    engine = SemanticClusteringEngine()
    return engine.cluster_documents(empty_docs)


@then("no TopicCluster sub-bundles should be returned")
def verify_empty_clusters(empty_clusters: list[TopicCluster]) -> None:
    assert len(empty_clusters) == 0


@given(
    (
        "a document about Machine Learning algorithms and another document about Deep "
        "Learning models"
    ),
    target_fixture="ml_docs",
)
def ml_docs_fixture() -> tuple[SourceDocument, SourceDocument]:
    doc1 = SourceDocument(
        id="ml_1",
        title="Machine Learning Basics",
        content="Machine learning algorithms regression classification dataset supervised models.",
    )
    doc2 = SourceDocument(
        id="ml_2",
        title="Deep Learning Networks",
        content="Deep learning neural networks backpropagation dataset gradient descent models.",
    )
    return (doc1, doc2)


@when(
    "computing pairwise TF-IDF vector similarity between the two documents",
    target_fixture="sim_score",
)
def compute_ml_similarity(ml_docs: tuple[SourceDocument, SourceDocument]) -> float:
    engine = SemanticClusteringEngine()
    return engine.compute_similarity(ml_docs[0], ml_docs[1])


@then("the calculated similarity score should be greater than 0.0")
def verify_similarity_score(sim_score: float) -> None:
    assert sim_score > 0.0
