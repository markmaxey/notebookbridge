from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument
from notebookbridge.services.bundle_optimizer import BundleOptimizer

scenarios("../../features/processing_targets/bundle_optimizer.feature")


@given("a list of 10 individual Markdown source documents", target_fixture="docs")
def docs_fixture() -> list[SourceDocument]:
    return [
        SourceDocument(
            source_id=f"doc_{i}",
            title=f"Article {i}",
            content=f"This is article text number {i}. " * 10,
            url=f"https://example.com/art{i}",
        )
        for i in range(10)
    ]


@when(
    "the BundleOptimizer generates consolidated sources with a 500,000-word limit",
    target_fixture="bundles",
)
def generate_bundles(docs: list[SourceDocument]) -> list[ConsolidatedSource]:
    optimizer = BundleOptimizer()
    return optimizer.create_optimal_bundles(docs, max_words_per_bundle=500000)


@then("all 10 documents should be packaged into a single consolidated source bundle")
def verify_single_bundle(bundles: list[ConsolidatedSource]) -> None:
    assert len(bundles) == 1
    assert len(bundles[0].source_ids) == 10


@given(
    "a list of 3 large Markdown source documents of 2000 words each",
    target_fixture="large_docs",
)
def large_docs_fixture() -> list[SourceDocument]:
    content = "word " * 2000
    return [
        SourceDocument(
            source_id=f"large_doc_{i}",
            title=f"Large Article {i}",
            content=content,
            url=f"https://example.com/large{i}",
        )
        for i in range(3)
    ]


@when(
    "the BundleOptimizer generates consolidated sources with a 5000-word limit",
    target_fixture="split_bundles",
)
def generate_split_bundles(large_docs: list[SourceDocument]) -> list[ConsolidatedSource]:
    optimizer = BundleOptimizer()
    return optimizer.create_optimal_bundles(large_docs, max_words_per_bundle=5000)


@then("the documents should be split into 2 consolidated source bundles")
def verify_split_bundles(split_bundles: list[ConsolidatedSource]) -> None:
    assert len(split_bundles) == 2
    assert len(split_bundles[0].source_ids) == 2
    assert len(split_bundles[1].source_ids) == 1


@given("an empty list of source documents", target_fixture="empty_docs")
def empty_docs_fixture() -> list[SourceDocument]:
    return []


@when(
    "the BundleOptimizer generates consolidated sources with default word limit",
    target_fixture="empty_bundles",
)
def generate_empty_bundles(empty_docs: list[SourceDocument]) -> list[ConsolidatedSource]:
    optimizer = BundleOptimizer()
    return optimizer.create_optimal_bundles(empty_docs)


@then("no consolidated source bundles should be returned")
def verify_empty_bundles(empty_bundles: list[ConsolidatedSource]) -> None:
    assert len(empty_bundles) == 0
