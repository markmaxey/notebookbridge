"""BDD step definitions for Feature 16.2 Resource Recommender."""

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import ConsolidatedSource, Notebook
from notebookbridge.services.resource_recommender import (
    ResourceRecommendation,
    ResourceRecommendationEngine,
)

scenarios("../../features/processing_targets/resource_recommender.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1: Suggesting candidate web resources based on notebook topic vector & description


@given(parsers.parse('a target notebook "{notebook_name}" containing existing source documents'))
def given_notebook_with_sources(context: dict[str, Any], notebook_name: str) -> None:
    source = ConsolidatedSource(
        id="src1",
        title="AI Ethics Overview",
        content=(
            "Algorithmic bias and transparency in artificial intelligence "
            "and machine learning models."
        ),
    )
    notebook = Notebook(id="nb1", name=notebook_name, sources=(source,))
    context["notebook"] = notebook


@given(parsers.parse('a user description "{description}"'))
def given_user_description(context: dict[str, Any], description: str) -> None:
    context["user_description"] = description


@when(
    parsers.parse(
        "the resource recommendation engine executes with max results "
        "{max_results:d} and similarity threshold {threshold:f}"
    )
)
def when_engine_executes(context: dict[str, Any], max_results: int, threshold: float) -> None:
    engine = ResourceRecommendationEngine()
    notebook = context.get("notebook")
    desc = context.get("user_description", "")
    blacklist = context.get("domain_blacklist")
    results = engine.recommend_resources(
        target_notebook=notebook,
        user_description=desc,
        max_results=max_results,
        similarity_threshold=threshold,
        domain_blacklist=blacklist,
    )
    context["results"] = results


@then(
    "candidate URLs matching the combined notebook topic vector and user description "
    "should be discovered"
)
def then_candidates_discovered(context: dict[str, Any]) -> None:
    results: list[ResourceRecommendation] = context["results"]
    assert len(results) > 0
    urls = [r.url for r in results]
    assert any("ai-ethics" in u or "bias" in u or "fairness" in u for u in urls)


@then("candidates should be ranked by semantic relevance score in an interactive checklist")
def then_candidates_ranked_in_checklist(context: dict[str, Any]) -> None:
    results: list[ResourceRecommendation] = context["results"]
    assert len(results) > 1
    scores = [r.relevance_score for r in results]
    assert scores == sorted(scores, reverse=True)
    checklist_items = [r.to_checklist_item() for r in results]
    assert all("url" in item and "relevance_score" in item for item in checklist_items)


# Scenario 2: Filtering candidate recommendations against domain blacklist & ethical policy


@given(parsers.parse('a target notebook "{notebook_name}" and user description "{description}"'))
def given_notebook_and_description(
    context: dict[str, Any], notebook_name: str, description: str
) -> None:
    notebook = Notebook(id="nb2", name=notebook_name)
    context["notebook"] = notebook
    context["user_description"] = description


@given(parsers.parse('a domain blacklist containing "{domain}"'))
def given_domain_blacklist(context: dict[str, Any], domain: str) -> None:
    context["domain_blacklist"] = [domain]


@when("candidate web resources are discovered for recommendation")
def when_discover_candidates_for_recommendation(context: dict[str, Any]) -> None:
    engine = ResourceRecommendationEngine()
    notebook = context.get("notebook")
    desc = context.get("user_description", "")
    blacklist = context.get("domain_blacklist")
    results = engine.recommend_resources(
        target_notebook=notebook,
        user_description=desc,
        domain_blacklist=blacklist,
    )
    context["results"] = results


@then(
    "blacklisted domain URLs and robots.txt disallowed paths "
    "should be filtered out from recommendations"
)
def then_filtered_out(context: dict[str, Any]) -> None:
    results: list[ResourceRecommendation] = context["results"]
    blacklist = context.get("domain_blacklist", [])
    for rec in results:
        for domain in blacklist:
            assert domain not in rec.url
        assert "/disallowed/" not in rec.url


# Scenario 3: Customizing max results and similarity threshold parameters for recommendation engine


@when(
    parsers.parse(
        "recommendation engine is configured with max results "
        "{max_results:d} and similarity threshold {threshold:f}"
    )
)
def when_engine_configured(context: dict[str, Any], max_results: int, threshold: float) -> None:
    engine = ResourceRecommendationEngine()
    notebook = context.get("notebook")
    desc = context.get("user_description", "")
    results = engine.recommend_resources(
        target_notebook=notebook,
        user_description=desc,
        max_results=max_results,
        similarity_threshold=threshold,
    )
    context["results"] = results
    context["configured_threshold"] = threshold


@then(parsers.parse("no more than {max_results:d} candidate URLs should be returned"))
def then_max_results_returned(context: dict[str, Any], max_results: int) -> None:
    results: list[ResourceRecommendation] = context["results"]
    assert len(results) <= max_results


@then(
    parsers.parse("all returned candidates must equal or exceed {threshold:f} similarity threshold")
)
def then_similarity_threshold_exceeded(context: dict[str, Any], threshold: float) -> None:
    results: list[ResourceRecommendation] = context["results"]
    assert len(results) > 0
    for rec in results:
        assert rec.relevance_score >= threshold


# Scenario 4: Handling notebook with no existing sources when generating resource suggestions


@given(parsers.parse('an empty target notebook "{notebook_name}"'))
def given_empty_notebook(context: dict[str, Any], notebook_name: str) -> None:
    notebook = Notebook(id="nb3", name=notebook_name, sources=())
    context["notebook"] = notebook


@when("resource recommendation engine is executed")
def when_engine_executed(context: dict[str, Any]) -> None:
    engine = ResourceRecommendationEngine()
    notebook = context.get("notebook")
    desc = context.get("user_description", "")
    results = engine.recommend_resources(
        target_notebook=notebook,
        user_description=desc,
    )
    context["results"] = results


@then(
    "candidate recommendations should be generated relying primarily on the user description prompt"
)
def then_relying_on_user_description(context: dict[str, Any]) -> None:
    results: list[ResourceRecommendation] = context["results"]
    assert len(results) > 0
    urls_and_titles = " ".join(f"{r.url} {r.title}" for r in results).lower()
    assert "quantum" in urls_and_titles or "computing" in urls_and_titles
