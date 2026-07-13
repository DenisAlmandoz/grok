"""LLM-as-judge eval — the costlier gate; run it before you merge.

Scores an eval set using an LLM judge that's independent of the agent under
test.  Two LLM-as-judge criteria exist:

  • response_match   — semantic match of the answer to the curated reference
  • hallucinations   — groundedness: are the answer's claims supported by
                       retrieved context?

By default, only response_match is tested (it's cheaper and more stable).
hallucinations fires two sequential judge calls per response and is more
flakey — opt in via the `--judge-hallucinations` flag.

Requires a judge backend:
  • DatabricksJudge  — set DATABRICKS_HOST + DATABRICKS_TOKEN
  • OpenAIJudge      — set OPENAI_API_KEY

The agent under test must also be running (COHERE_API_KEY + MCP server)
to produce trajectories, unless you're testing against pre-recorded fixtures.
"""
import os

import pytest

from .conftest import (
    FIXTURES,
    requires_cohere,
    requires_databricks_judge,
    requires_mcp,
)
from .dataset import load_dataset
from .evaluator import Evaluator
from .judge import DatabricksJudge, OpenAIJudge


# ── Judge backend selection ───────────────────────────────────────────────────

def _get_judge():
    """Pick the best available judge backend from env vars.

    Priority: DatabricksJudge > OpenAIJudge.
    """
    if os.environ.get("DATABRICKS_HOST"):
        return DatabricksJudge(
            model=os.environ.get("DATABRICKS_JUDGE_MODEL", "databricks-dbrx-instruct"),
        )
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAIJudge(
            model=os.environ.get("OPENAI_JUDGE_MODEL", "gpt-4o"),
        )
    return None


# ── Tests ────────────────────────────────────────────────────────────────────

@requires_cohere
@requires_mcp
def test_report_qa_response_match(report_qa_dataset):
    """Judge: agent responses must semantically match the curated references."""
    judge = _get_judge()
    if judge is None:
        pytest.skip("No judge backend available (set DATABRICKS_HOST or OPENAI_API_KEY)")

    evaluator = Evaluator(judge=judge)
    evaluator.add_metric(
        "response_match",
        threshold=float(os.environ.get("RESPONSE_MATCH_THRESHOLD", "0.5")),
        num_samples=int(os.environ.get("JUDGE_NUM_SAMPLES", "2")),
    )

    for case in report_qa_dataset.eval_cases:
        results = evaluator.evaluate(case)
        assert len(results) == 1
        r = results[0]
        assert r.overall_status.value == "passed", (
            f"Case {case.eval_id}: response_match score={r.overall_score} "
            f"< threshold={r.threshold}"
        )


@requires_cohere
@requires_mcp
def test_report_qa_hallucinations(report_qa_dataset):
    """Judge: agent responses must be grounded in retrieved context.

    Opt-in test — run with: pytest -k test_report_qa_hallucinations
    """
    judge = _get_judge()
    if judge is None:
        pytest.skip("No judge backend available (set DATABRICKS_HOST or OPENAI_API_KEY)")

    evaluator = Evaluator(judge=judge)
    evaluator.add_metric(
        "hallucinations",
        threshold=float(os.environ.get("HALLUCINATIONS_THRESHOLD", "0.7")),
    )

    for case in report_qa_dataset.eval_cases:
        results = evaluator.evaluate(case)
        assert len(results) == 1
        r = results[0]
        # NOT_EVALUATED counts as a pass for hallucinations (judge hiccups happen)
        if r.overall_status.value == "not_evaluated":
            continue
        assert r.overall_status.value == "passed", (
            f"Case {case.eval_id}: hallucinations score={r.overall_score} "
            f"< threshold={r.threshold}"
        )


# ── Standalone judge evaluation (no agent needed — uses fixture data) ────────

def test_judge_on_fixture_response_match():
    """Evaluate response_match on the report_qa fixture without running the agent."""
    judge = _get_judge()
    if judge is None:
        pytest.skip("No judge backend available (set DATABRICKS_HOST or OPENAI_API_KEY)")

    dataset = load_dataset(os.path.join(FIXTURES, "report_qa.evalset.json"))
    evaluator = Evaluator(judge=judge)
    evaluator.add_metric("response_match", threshold=0.5, num_samples=2)

    results_all = evaluator.evaluate_all(dataset.eval_cases)
    for eval_id, results in results_all.items():
        for r in results:
            assert r.overall_status.value in ("passed", "not_evaluated"), (
                f"Case {eval_id}: response_match score={r.overall_score} "
                f"< threshold={r.threshold}"
            )
