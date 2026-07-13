"""Fast, deterministic eval — the cheap gate you run on every change.

No LLM judge, no cloud, no cost beyond running the agent itself.  This is the
suite your CI gates on for every commit.  It checks the **process**, not answer
quality:

  • delegated_and_retrieved  — did the supervisor delegate to kb_agent and
    call search_article?  (tool NAMES only)
  • routed_to_web_search    — did the supervisor delegate to web_search_agent
    and call exa_search?  (tool NAMES only)
  • retrieval_returned_context — did the search tools return non-empty results?

Why not compare tool arguments?  Our search queries are LLM-generated and vary
every run, so an exact-arg check can never pass reliably for a generative agent.
Answer *quality* (groundedness, semantic match) lives in the judge suite —
test_judge.py.

Requires the agent's runtime deps because it must actually run to produce a
trajectory: COHERE_API_KEY (agent model) and a reachable MCP Search server
over HTTP (which talks to Qdrant).
Bring the server up with `docker compose up -d mcp qdrant`.
"""
import pytest

from .conftest import requires_cohere, requires_exa, requires_mcp
from .dataset import load_dataset
from .evaluator import Evaluator
from .trajectory_metrics import (
    delegated_and_retrieved,
    retrieval_returned_context,
    routed_to_web_search,
)


# ── KB search branch ─────────────────────────────────────────────────────────

@requires_cohere
@requires_mcp
def test_kb_search_delegates_and_retrieves(kb_dataset):
    """KB branch: the supervisor must delegate to kb_agent and call search_article."""
    for case in kb_dataset.eval_cases:
        result = delegated_and_retrieved(case)
        assert result.overall_score == 1.0, (
            f"Case {case.eval_id}: expected delegation to kb_agent + search_article, "
            f"got score={result.overall_score}"
        )


@requires_cohere
@requires_mcp
def test_kb_search_retrieval_has_context(kb_dataset):
    """KB branch: search_article must return non-empty context."""
    for case in kb_dataset.eval_cases:
        result = retrieval_returned_context(case)
        assert result.overall_score == 1.0, (
            f"Case {case.eval_id}: expected non-empty retrieval, "
            f"got score={result.overall_score}"
        )


# ── Web search branch ────────────────────────────────────────────────────────

@requires_cohere
@requires_exa
def test_web_search_routes_and_searches(web_dataset):
    """Web branch: a 'latest news' question must route to web_search_agent and call exa_search."""
    for case in web_dataset.eval_cases:
        result = routed_to_web_search(case)
        assert result.overall_score == 1.0, (
            f"Case {case.eval_id}: expected delegation to web_search_agent + exa_search, "
            f"got score={result.overall_score}"
        )


@requires_cohere
@requires_exa
def test_web_search_retrieval_has_context(web_dataset):
    """Web branch: exa_search must return non-empty context."""
    for case in web_dataset.eval_cases:
        result = retrieval_returned_context(case)
        assert result.overall_score == 1.0, (
            f"Case {case.eval_id}: expected non-empty retrieval, "
            f"got score={result.overall_score}"
        )


# ── Evaluator integration (optional — tests the full Evaluator pipeline) ─────

def test_evaluator_trajectory_metric(kb_dataset):
    """Evaluator can run TrajectoryMetric on the KB fixture (no agent needed — fixture has the trajectory)."""
    evaluator = Evaluator()
    evaluator.add_metric(
        "trajectory",
        target_agent="kb_agent",
        search_tool="search_article",
    )

    for case in kb_dataset.eval_cases:
        results = evaluator.evaluate(case)
        assert len(results) == 1
        r = results[0]
        assert r.overall_score == 1.0, (
            f"Case {case.eval_id}: trajectory score={r.overall_score}, "
            f"expected 1.0"
        )


def test_evaluator_retrieval_metric(kb_dataset):
    """Evaluator can run RetrievalMetric on the KB fixture."""
    evaluator = Evaluator()
    evaluator.add_metric(
        "retrieval",
        search_tools={"search_article"},
    )

    for case in kb_dataset.eval_cases:
        results = evaluator.evaluate(case)
        assert len(results) == 1
        r = results[0]
        assert r.overall_score == 1.0, (
            f"Case {case.eval_id}: retrieval score={r.overall_score}, "
            f"expected 1.0"
        )


def test_evaluator_multiple_metrics(kb_dataset):
    """Evaluator can run multiple metrics in one pass."""
    evaluator = Evaluator()
    evaluator.add_metric(
        "trajectory",
        target_agent="kb_agent",
        search_tool="search_article",
    )
    evaluator.add_metric(
        "retrieval",
        search_tools={"search_article"},
    )

    for case in kb_dataset.eval_cases:
        results = evaluator.evaluate(case)
        assert len(results) == 2
        for r in results:
            assert r.overall_score == 1.0, (
                f"Case {case.eval_id}: {r.metric_name} score={r.overall_score}, "
                f"expected 1.0"
            )
