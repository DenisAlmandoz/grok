"""Custom deterministic eval metrics for the multi-agent RAG system.

Standalone equivalents of the ADK-based trajectory_metrics.py — uses only
eval_framework types, no google.adk dependency.

These are convenience wrappers around the Metric classes in metrics.py,
exposed as simple functions for use in pytest or the regression gate.

Three layers, free and deterministic:

  PROCESS    — delegated_and_retrieved   : routed to kb_agent AND called search_article
               routed_to_web_search      : routed to web_search_agent AND called exa_search
               (checks tool NAMES, ignores the volatile query arg)
  RETRIEVAL  — retrieval_returned_context: the search tool actually returned non-empty results
               (reads tool_responses — i.e. what the vector DB / web search handed back)

Answer *quality* (is the answer faithful to what was retrieved?) needs judgement and lives in
the judge suite — hallucinations (groundedness) + response_match (semantic match).

Usage:
    from eval_framework.trajectory_metrics import (
        delegated_and_retrieved,
        routed_to_web_search,
        retrieval_returned_context,
    )

    results = delegated_and_retrieved(eval_case)
"""
from __future__ import annotations

from typing import Any

from .models import EvalCase, EvalResult, EvalStatus, Invocation, PerInvocationResult

# The search tools whose output counts as "retrieved context".
_SEARCH_TOOLS = {"search_article", "exa_search"}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _names_and_delegations(inv: Invocation) -> tuple[set[str], set[str]]:
    """Return (set of tool names called, set of agent_names transferred to)."""
    names: set[str] = set()
    agents: set[str] = set()
    data = inv.intermediate_data
    if not data:
        return names, agents
    for tc in data.tool_calls:
        names.add(tc.name)
        if tc.name == "transfer_to_agent" and tc.args.get("agent_name"):
            agents.add(tc.args["agent_name"])
    return names, agents


def _retrieved_text(inv: Invocation) -> str:
    """Concatenate the search tools' RESPONSES into one string."""
    data = inv.intermediate_data
    if not data:
        return ""
    chunks: list[str] = []
    for resp in data.tool_responses:
        if resp.name in _SEARCH_TOOLS:
            chunks.append(str(resp.response or ""))
    return "\n".join(chunks)


def _make_result(per_invocation: list[PerInvocationResult]) -> EvalResult:
    """Build an EvalResult from a list of PerInvocationResult."""
    scores = [r.score for r in per_invocation if r.score is not None]
    overall = sum(scores) / len(scores) if scores else 0.0
    return EvalResult(
        metric_name="custom",
        overall_score=overall,
        overall_status=EvalStatus.PASSED if overall >= 1.0 else EvalStatus.FAILED,
        threshold=1.0,
        per_invocation_results=per_invocation,
    )


def _score_path(
    invocations: list[Invocation],
    target_agent: str,
    search_tool: str,
) -> EvalResult:
    """Score invocations: 1.0 if transfer_to_agent→target_agent AND search_tool called."""
    out: list[PerInvocationResult] = []
    for inv in invocations:
        names, agents = _names_and_delegations(inv)
        ok = (
            "transfer_to_agent" in names
            and target_agent in agents
            and search_tool in names
        )
        out.append(PerInvocationResult(
            invocation_id=inv.invocation_id,
            score=1.0 if ok else 0.0,
            status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
            detail="" if ok else f"missing {target_agent} or {search_tool}",
        ))
    return _make_result(out)


# ── PROCESS metrics (which branch + did it search) ───────────────────────────

def delegated_and_retrieved(
    eval_case: EvalCase,
    **params: Any,
) -> EvalResult:
    """1.0 if the supervisor delegated to kb_agent AND called search_article. Ignores args."""
    return _score_path(eval_case.conversation, "kb_agent", "search_article")


def routed_to_web_search(
    eval_case: EvalCase,
    **params: Any,
) -> EvalResult:
    """1.0 if the supervisor delegated to web_search_agent AND called exa_search. Ignores args."""
    return _score_path(eval_case.conversation, "web_search_agent", "exa_search")


# ── RETRIEVAL metric (did the vector DB / web hand back anything) ────────────

def retrieval_returned_context(
    eval_case: EvalCase,
    *,
    min_length: int = 40,
    **params: Any,
) -> EvalResult:
    """1.0 if a search tool returned non-empty results — i.e. retrieval actually grounded on something.

    Reads `tool_responses` (the chunks the vector DB / web search returned), not the answer.
    This is the deterministic half of groundedness: "did we fetch anything to ground on?".
    The judge's hallucinations metric is the other half: "is the answer faithful to it?".
    """
    out: list[PerInvocationResult] = []
    for inv in eval_case.conversation:
        text = _retrieved_text(inv)
        ok = (
            len(text) > min_length
            and "'results': []" not in text
            and '"results": []' not in text
        )
        out.append(PerInvocationResult(
            invocation_id=inv.invocation_id,
            score=1.0 if ok else 0.0,
            status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
            detail=f"retrieved {len(text)} chars" if ok else "empty retrieval",
        ))
    return _make_result(out)


# ── Registry for custom metrics ──────────────────────────────────────────────

CUSTOM_METRICS = {
    "delegated_and_retrieved": delegated_and_retrieved,
    "routed_to_web_search": routed_to_web_search,
    "retrieval_returned_context": retrieval_returned_context,
}


def register() -> None:
    """Register custom metrics with the eval_framework registry.

    Idempotent.  Call once before evaluating (conftest.py does it).
    """
    from .registry import registry

    # Wrap each function as a Metric-compatible callable by registering a
    # thin Metric subclass that delegates to the function.
    for name, fn in CUSTOM_METRICS.items():
        if not registry.has(name):
            _register_wrapped_metric(name, fn)


def _register_wrapped_metric(name: str, fn: Any) -> None:
    """Create and register a Metric subclass that wraps a plain function."""
    from .metrics import Metric

    def evaluate(self, invocations, expected=None, **params):
        # Build a temporary EvalCase from the invocations
        case = EvalCase(
            eval_id="inline",
            conversation=invocations,
        )
        return fn(case, **params)

    metric_cls = type(
        f"_{name.title().replace('_', '')}Metric",
        (Metric,),
        {"name": name, "evaluate": evaluate},
    )
    registry.register(name, metric_cls)
