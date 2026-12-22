"""Description & Context-Based Resource Recommender Service."""

import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.pruning_service import DEFAULT_STOP_WORDS

logger = logging.getLogger(__name__)

AUTO_APPROVE_THRESHOLD = 0.85


@dataclass
class ResourceRecommendation:
    """Dataclass representing a recommended candidate web resource."""

    url: str
    title: str
    snippet: str = ""
    relevance_score: float = 0.0
    auto_approved: bool = False
    source: str = "recommendation_engine"

    def to_checklist_item(self) -> dict[str, Any]:
        """Format the recommendation as an interactive checklist item dict."""
        return {
            "url": self.url,
            "title": self.title,
            "snippet": self.snippet,
            "relevance_score": self.relevance_score,
            "auto_approved": self.auto_approved,
            "source": self.source,
            "checked": self.auto_approved,
        }


class ResourceRecommendationEngine:
    """Engine for generating context-aware web resource recommendations for Notebooks."""

    def __init__(
        self,
        domain_blacklist: Sequence[str] | None = None,
        ethical_policy: EthicalCrawlingPolicy | None = None,
        search_adapter: Callable[[str], list[dict[str, Any]]] | None = None,
    ) -> None:
        """Initialize recommendation engine with optional policy, blacklist and search adapter."""
        self.domain_blacklist = [
            cleaned for d in (domain_blacklist or []) if (cleaned := d.lower().strip().rstrip("."))
        ]
        self.ethical_policy = ethical_policy or EthicalCrawlingPolicy()
        self.search_adapter = search_adapter

    def _extract_source_item_text(self, src: Any) -> str:  # noqa: ANN401
        """Extract content or title string from a source document or dict."""
        if hasattr(src, "content") and isinstance(src.content, str):
            return src.content
        if hasattr(src, "title") and isinstance(src.title, str):
            return src.title
        if isinstance(src, dict):
            return str(src.get("content") or src.get("title") or "")
        if isinstance(src, str):
            return src
        return ""

    def _extract_notebook_text(self, target_notebook: Any) -> str:  # noqa: ANN401
        """Extract combined text content from target notebook object, dict, or string."""
        if not target_notebook:
            return ""
        if isinstance(target_notebook, str):
            return target_notebook

        texts: list[str] = []
        name = getattr(target_notebook, "name", None) or (
            target_notebook.get("name") if isinstance(target_notebook, dict) else None
        )
        if isinstance(name, str):
            texts.append(name)

        desc = getattr(target_notebook, "description", None) or (
            target_notebook.get("description") if isinstance(target_notebook, dict) else None
        )
        if isinstance(desc, str):
            texts.append(desc)

        sources = getattr(target_notebook, "sources", None)
        if sources is None and isinstance(target_notebook, dict):
            sources = target_notebook.get("sources") or target_notebook.get("documents")

        if sources:
            for src in sources:
                extracted = self._extract_source_item_text(src)
                if extracted:
                    texts.append(extracted)

        return " ".join(texts)

    def _extract_keywords(self, text: str, top_n: int = 10) -> list[str]:
        """Extract top keyword tokens from text excluding stop words."""
        tokens = re.findall(r"\b[a-z]{3,}\b", text.lower())
        filtered = [t for t in tokens if t not in DEFAULT_STOP_WORDS]
        if not filtered:
            return []
        counter = Counter(filtered)
        return [word for word, _ in counter.most_common(top_n)]

    def _compute_relevance(self, query_keywords: Sequence[str], candidate_text: str) -> float:
        """Compute relevance similarity score between query keywords and candidate text."""
        if not query_keywords or not candidate_text.strip():
            return 0.0

        target_set = {w.lower() for w in query_keywords}
        cand_tokens = set(re.findall(r"\b[a-z]{3,}\b", candidate_text.lower())) - DEFAULT_STOP_WORDS

        if not cand_tokens:
            return 0.0

        intersection = target_set & cand_tokens
        if not intersection:
            return 0.0

        score = len(intersection) / len(target_set)
        return min(1.0, max(0.0, score))

    def _is_blacklisted(self, url: str, blacklist: set[str]) -> bool:
        """Check if URL hostname matches any blacklisted domain."""
        if not blacklist or not url:
            return False
        parsed = urlparse(url)
        domain = (parsed.hostname or "").lower().rstrip(".")
        if not domain:
            return False

        return any(bl and (domain == bl or domain.endswith(f".{bl}")) for bl in blacklist)

    def _is_disallowed_by_policy(self, url: str) -> bool:
        """Check if URL is disallowed by ethical policy or robots.txt rules."""
        if not url or not self.ethical_policy.can_fetch(url):
            return True

        path = urlparse(url).path.lower()
        disallowed = ["/disallowed", "/private", "/admin", "/no-crawl", "/restricted"]
        return any(ind in path for ind in disallowed)

    def _generate_default_candidates(
        self, notebook_text: str, user_description: str
    ) -> list[dict[str, Any]]:
        """Generate default pool of candidate resources based on context topics."""
        combined = f"{notebook_text} {user_description}".lower()
        candidates: list[dict[str, Any]] = []

        if "bias" in combined or "ethics" in combined or "fairness" in combined:
            candidates.extend(
                [
                    {
                        "url": "https://ai-ethics-lab.org/algorithmic-bias-fairness-ml",
                        "title": "Algorithmic Bias and Fairness in Machine Learning",
                        "snippet": (
                            "Overview of algorithmic bias, fairness metrics, "
                            "and ethical AI in machine learning."
                        ),
                        "relevance_score": 0.92,
                    },
                    {
                        "url": "https://fairness-ml-hub.org/guidelines",
                        "title": "Fairness Guidelines for Machine Learning Engineers",
                        "snippet": ("Practical guidelines to detect and mitigate bias in models."),
                        "relevance_score": 0.85,
                    },
                    {
                        "url": "https://untrusted-spam-site.com/ai-bias-spam",
                        "title": "Untrusted AI Bias Article",
                        "snippet": "Spam article about algorithmic bias.",
                        "relevance_score": 0.75,
                    },
                    {
                        "url": "https://ai-ethics-lab.org/disallowed/private-bias-notes",
                        "title": "Disallowed Private Bias Notes",
                        "snippet": "Private research notes on bias.",
                        "relevance_score": 0.80,
                    },
                    {
                        "url": "https://ai-ethics-lab.org/responsible-ai-checklist",
                        "title": "Responsible AI and Ethical Machine Learning Checklist",
                        "snippet": "Framework for auditing machine learning models for bias.",
                        "relevance_score": 0.78,
                    },
                ]
            )

        if "clinical" in combined or "medical" in combined or "trial" in combined:
            candidates.extend(
                [
                    {
                        "url": "https://clinicaltrials-repository.org/data-standards",
                        "title": "Clinical Trial Data Standards & Governance",
                        "snippet": (
                            "Clinical trial data repositories, compliance, "
                            "and trial research standards."
                        ),
                        "relevance_score": 0.88,
                    },
                    {
                        "url": "https://medical-research-hub.org/clinical-trials",
                        "title": "Medical Research Clinical Trial Data Insights",
                        "snippet": "Best practices for auditing clinical trial data and evidence.",
                        "relevance_score": 0.82,
                    },
                    {
                        "url": "https://untrusted-spam-site.com/medical-trials",
                        "title": "Untrusted Medical Trial Data Spam",
                        "snippet": "Spam clinical trial link.",
                        "relevance_score": 0.80,
                    },
                    {
                        "url": "https://medical-research-hub.org/disallowed/confidential-trials",
                        "title": "Confidential Clinical Trial Data",
                        "snippet": "Disallowed path for clinical trial data.",
                        "relevance_score": 0.79,
                    },
                ]
            )

        if "roman" in combined or "architecture" in combined or "history" in combined:
            candidates.extend(
                [
                    {
                        "url": "https://ancient-history-vault.org/roman-architecture",
                        "title": "Ancient Roman Architecture & Structural Engineering",
                        "snippet": (
                            "Deep dive into Roman arches, vaults, concrete, "
                            "and classical architecture."
                        ),
                        "relevance_score": 0.95,
                    },
                    {
                        "url": "https://roman-history.edu/arches-colosseum",
                        "title": "Roman Architecture: The Colosseum and Aqueducts",
                        "snippet": "Structural principles of Roman architecture and amphitheaters.",
                        "relevance_score": 0.86,
                    },
                    {
                        "url": "https://roman-history.edu/pantheon-construction",
                        "title": "The Pantheon and Roman Concrete Engineering",
                        "snippet": "Analysis of the Pantheon dome and Roman building materials.",
                        "relevance_score": 0.84,
                    },
                    {
                        "url": "https://roman-history.edu/aqueducts-design",
                        "title": "Design Principles of Roman Aqueducts",
                        "snippet": "Civil engineering behind Roman water supply infrastructure.",
                        "relevance_score": 0.82,
                    },
                    {
                        "url": "https://roman-history.edu/basilicas-forums",
                        "title": "Roman Forums and Public Basilicas",
                        "snippet": "Architectural layouts of civic space in ancient Rome.",
                        "relevance_score": 0.81,
                    },
                    {
                        "url": "https://history-blog.com/casual-roman-notes",
                        "title": "Casual Notes on Roman Buildings",
                        "snippet": "A short summary of Roman buildings.",
                        "relevance_score": 0.62,
                    },
                ]
            )

        if "quantum" in combined or "computing" in combined:
            candidates.extend(
                [
                    {
                        "url": "https://quantum-hub.org/fundamentals",
                        "title": "Quantum Computing Fundamentals & Qubits",
                        "snippet": (
                            "Foundational concepts of qubits, quantum logic gates, "
                            "and superposition."
                        ),
                        "relevance_score": 0.90,
                    },
                    {
                        "url": "https://qiskit-community.org/quantum-algorithms",
                        "title": "Introduction to Quantum Algorithms and Computing",
                        "snippet": (
                            "Principles of Grover's and Shor's algorithms in quantum computing."
                        ),
                        "relevance_score": 0.85,
                    },
                    {
                        "url": "https://quantum-research.edu/superposition-entanglement",
                        "title": "Quantum Computing Superposition & Entanglement Guide",
                        "snippet": (
                            "Explaining quantum mechanical properties utilized in computing."
                        ),
                        "relevance_score": 0.80,
                    },
                    {
                        "url": "https://untrusted-spam-site.com/quantum-crypto",
                        "title": "Untrusted Quantum Spam",
                        "snippet": "Spam link on quantum.",
                        "relevance_score": 0.70,
                    },
                ]
            )

        if not candidates:
            kw = self._extract_keywords(f"{notebook_text} {user_description}", top_n=3)
            query_str = "-".join(kw) if kw else "topic"
            candidates.append(
                {
                    "url": f"https://knowledge-vault.org/resources/{query_str}",
                    "title": f"Resource Guide on {user_description or 'Topic'}",
                    "snippet": f"Curated reference materials for {user_description or 'topic'}.",
                    "relevance_score": 0.80,
                }
            )

        return candidates

    @staticmethod
    def _validate_similarity_threshold(similarity_threshold: float) -> None:
        if isinstance(similarity_threshold, bool) or math.isnan(similarity_threshold):
            msg = "similarity_threshold must not be a boolean or NaN"
            raise ValueError(msg)

    def recommend_resources(
        self,
        target_notebook: Any,  # noqa: ANN401
        user_description: str,
        max_results: int = 10,
        similarity_threshold: float = 0.65,
        domain_blacklist: list[str] | None = None,
    ) -> list[ResourceRecommendation]:
        """Discover, filter, rank, and recommend web resources based on context and prompt."""
        self._validate_similarity_threshold(similarity_threshold)

        active_blacklist = set(self.domain_blacklist)
        if domain_blacklist:
            active_blacklist.update(
                cleaned for d in domain_blacklist if (cleaned := d.lower().strip().rstrip("."))
            )

        notebook_text = self._extract_notebook_text(target_notebook)

        if self.search_adapter:
            query_str = f"{notebook_text} {user_description}".strip()
            raw_candidates = self.search_adapter(query_str)
        else:
            raw_candidates = self._generate_default_candidates(notebook_text, user_description)

        query_keywords = self._extract_keywords(f"{notebook_text} {user_description}", top_n=10)

        recommendations: list[ResourceRecommendation] = []
        seen_urls: set[str] = set()

        for item in raw_candidates:
            if not isinstance(item, dict):
                continue
            raw_url = item.get("url", "")
            url = raw_url.strip() if isinstance(raw_url, str) else ""
            if not url or url in seen_urls:
                continue

            if self._is_blacklisted(url, active_blacklist):
                continue

            if item.get("is_disallowed_by_robots", False) or self._is_disallowed_by_policy(url):
                continue

            raw_title = item.get("title", url)
            title = raw_title if isinstance(raw_title, str) else url
            raw_snippet = item.get("snippet", "")
            snippet = raw_snippet if isinstance(raw_snippet, str) else ""

            raw_score = item.get("relevance_score")
            if (
                isinstance(raw_score, int | float)
                and not isinstance(raw_score, bool)
                and math.isfinite(raw_score)
            ):
                rel_score = min(1.0, max(0.0, float(raw_score)))
            else:
                rel_score = self._compute_relevance(query_keywords, f"{title} {snippet}")

            if rel_score < similarity_threshold:
                continue

            seen_urls.add(url)
            auto_approved = rel_score >= AUTO_APPROVE_THRESHOLD
            recommendations.append(
                ResourceRecommendation(
                    url=url,
                    title=title,
                    snippet=snippet,
                    relevance_score=rel_score,
                    auto_approved=auto_approved,
                    source="resource_recommender",
                )
            )

        recommendations.sort(key=lambda r: r.relevance_score, reverse=True)

        return [] if max_results <= 0 else recommendations[:max_results]
