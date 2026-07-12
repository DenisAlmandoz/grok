"""Built-in metrics for the evaluation framework.

All metrics follow the same interface:

    evaluate(invocations, expected=None, **params) -> EvalResult

Two families:

  DETERMINISTIC (free, no LLM calls)
  ────────────────────────────────────
  TrajectoryMetric        – did the agent route to the right sub-agent / call
                            the right tools?  Checks tool *names* only.
  RetrievalMetric         – did the search tools return non-empty context?
  ToolCountMetric         – did the agent use between min and max tool calls?

  LLM-AS-JUDGE (costs money, needs a judge model)
  ────────────────────────────────────────────────
  ResponseMatchMetric     – semantic match to a reference answer.
  HallucinationsMetric    – groundedness: are claims supported by context?

Extend by subclassing `Metric` and implementing `evaluate()`.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, Optional

from .models import (
    EvalCase,
    EvalResult,
    EvalStatus,
    Invocation,
    PerInvocationResult,
)


# ── Base class ───────────────────────────────────────────────────────────────

class Metric(ABC):
    """Abstract base for all metrics.

    Subclasses must implement `evaluate()`.  The registry resolves metric
    names to classes; instantiate with `MetricClass(**params)`.
    """

    name: str = "base"

    @abstractmethod
    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        **params: Any,
    ) -> EvalResult:
        """Score `invocations` (optionally against `expected`).

        Returns an EvalResult with overall_score and per-invocation scores.
        """
        ...

    def _score(self, value: float, threshold: float) -> EvalStatus:
        if value is None:
            return EvalStatus.NOT_EVALUATED
        return EvalStatus.PASSED if value >= threshold else EvalStatus.FAILED


# ── Deterministic metrics ────────────────────────────────────────────────────

class TrajectoryMetric(Metric):
    """Did the agent route to the right sub-agent and call the right tool?

    Checks tool *names* only — ignores volatile query arguments that the
    LLM generates differently each run.

    Parameters:
        target_agent:   expected agent name (from transfer_to_agent args)
        search_tool:    expected tool name that must appear in the trajectory
    """

    name = "trajectory"

    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        *,
        target_agent: str = "",
        search_tool: str = "",
        transfer_tool: str = "transfer_to_agent",
        threshold: float = 1.0,
        **params: Any,
    ) -> EvalResult:
        results: list[PerInvocationResult] = []
        for inv in invocations:
            ok = self._check(inv, target_agent, search_tool, transfer_tool)
            results.append(PerInvocationResult(
                invocation_id=inv.invocation_id,
                score=1.0 if ok else 0.0,
                status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
                detail="" if ok else f"missing {target_agent} or {search_tool}",
            ))

        scores = [r.score for r in results if r.score is not None]
        overall = sum(scores) / len(scores) if scores else 0.0
        return EvalResult(
            metric_name=self.name,
            overall_score=overall,
            overall_status=self._score(overall, threshold),
            threshold=threshold,
            per_invocation_results=results,
        )

    @staticmethod
    def _check(
        inv: Invocation, target_agent: str, search_tool: str, transfer_tool: str
    ) -> bool:
        data = inv.intermediate_data
        if not data:
            return False
        tool_names = {tc.name for tc in data.tool_calls}
        # Check transfer_to_agent was called with the right agent_name
        if target_agent:
            transferred = any(
                tc.name == transfer_tool
                and tc.args.get("agent_name") == target_agent
                for tc in data.tool_calls
            )
        else:
            transferred = True  # no agent check requested
        # Check the search tool was called
        called_search = search_tool in tool_names if search_tool else True
        return transferred and called_search


class RetrievalMetric(Metric):
    """Did the search tools actually return non-empty context?

    Reads `tool_responses` — what the vector DB / web search handed back.
    The deterministic half of groundedness: "did we fetch anything?"
    The LLM-judge hallucinations metric is the other half: "is the answer
    faithful to what we fetched?"

    Parameters:
        search_tools:   set of tool names whose responses count as context
        min_length:     minimum total characters for "non-empty"
    """

    name = "retrieval"

    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        *,
        search_tools: set[str] | None = None,
        min_length: int = 40,
        threshold: float = 1.0,
        **params: Any,
    ) -> EvalResult:
        search_tools = search_tools or set()
        results: list[PerInvocationResult] = []
        for inv in invocations:
            text = self._retrieved_text(inv, search_tools)
            ok = len(text) > min_length and "'results': []" not in text
            results.append(PerInvocationResult(
                invocation_id=inv.invocation_id,
                score=1.0 if ok else 0.0,
                status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
                detail=f"retrieved {len(text)} chars" if ok else "empty retrieval",
            ))

        scores = [r.score for r in results if r.score is not None]
        overall = sum(scores) / len(scores) if scores else 0.0
        return EvalResult(
            metric_name=self.name,
            overall_score=overall,
            overall_status=self._score(overall, threshold),
            threshold=threshold,
            per_invocation_results=results,
        )

    @staticmethod
    def _retrieved_text(inv: Invocation, search_tools: set[str]) -> str:
        data = inv.intermediate_data
        if not data:
            return ""
        chunks: list[str] = []
        for resp in data.tool_responses:
            if resp.name in search_tools:
                chunks.append(str(resp.response or ""))
        return "\n".join(chunks)


class ToolCountMetric(Metric):
    """Did the agent use between min and max tool calls?

    Useful for asserting the agent didn't go off the rails with too many
    tool calls, or conversely that it didn't skip tool use entirely.

    Parameters:
        min_calls:  minimum tool calls expected (inclusive)
        max_calls:  maximum tool calls expected (inclusive, 0 = unlimited)
    """

    name = "tool_count"

    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        *,
        min_calls: int = 1,
        max_calls: int = 0,
        threshold: float = 1.0,
        **params: Any,
    ) -> EvalResult:
        results: list[PerInvocationResult] = []
        for inv in invocations:
            data = inv.intermediate_data
            count = len(data.tool_calls) if data else 0
            ok_min = count >= min_calls
            ok_max = max_calls <= 0 or count <= max_calls
            ok = ok_min and ok_max
            results.append(PerInvocationResult(
                invocation_id=inv.invocation_id,
                score=1.0 if ok else 0.0,
                status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
                detail=f"{count} tool calls",
            ))

        scores = [r.score for r in results if r.score is not None]
        overall = sum(scores) / len(scores) if scores else 0.0
        return EvalResult(
            metric_name=self.name,
            overall_score=overall,
            overall_status=self._score(overall, threshold),
            threshold=threshold,
            per_invocation_results=results,
        )


# ── LLM-as-judge metrics (prompt templates only — judge backend in judge.py) ─

RESPONSE_MATCH_PROMPT = """You are an expert rater for an AI agent.
The primary focus is to check correctness of the model response.

Compare the agent's response to a reference response and decide if the agent's
response is valid.  Be flexible: allow different formats, extra information,
and rewording as long as the key entities match.

Below are the inputs:
{{
  "User prompt": {prompt},
  "Agent response": {response},
  "Reference response": {reference}
}}

Answer with a JSON object:
{{
  "reasoning": "<brief explanation>",
  "is_the_agent_response_valid": "valid" or "invalid"
}}"""

HALLUCINATIONS_SEGMENTER_PROMPT = """Segment the following response into individual sentences.
Copy each sentence word by word. Wrap each in <sentence>...</sentence> tags.

Response:
{response}

Output:"""

HALLUCINATIONS_VALIDATOR_PROMPT = """You are a fact-checking assistant.
Given a context and sentences from a model response, classify each sentence:

- **supported**: entailed by the context
- **unsupported**: not entailed
- **contradictory**: falsified by the context
- **not_applicable**: opinion, greeting, or non-factual

Context:
{context}

Sentences:
{sentences}

For each sentence output:
sentence: <text>
label: <supported|unsupported|contradictory|not_applicable>
rationale: <brief explanation>"""


class ResponseMatchMetric(Metric):
    """Semantic match of agent response to a curated reference.

    Requires an LLM judge.  This metric provides the prompt template;
    the actual LLM call is handled by the judge backend in judge.py.

    The metric stores the prompt so the evaluator can send it to the judge.
    """

    name = "response_match"

    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        *,
        threshold: float = 0.6,
        judge_model: str = "gemini-2.5-flash",
        num_samples: int = 2,
        judge_scores: dict[str, float] | None = None,
        **params: Any,
    ) -> EvalResult:
        """Evaluate response match.

        If `judge_scores` is provided (mapping invocation_id → score 0.0/1.0),
        use it directly.  Otherwise return NOT_EVALUATED — the judge backend
        in judge.py fills this in.
        """
        results: list[PerInvocationResult] = []
        for inv in invocations:
            score = (judge_scores or {}).get(inv.invocation_id)
            status = self._score(score, threshold) if score is not None else EvalStatus.NOT_EVALUATED
            results.append(PerInvocationResult(
                invocation_id=inv.invocation_id,
                score=score,
                status=status,
                detail=f"judge score: {score}" if score is not None else "not evaluated",
            ))

        scores = [r.score for r in results if r.score is not None]
        overall = sum(scores) / len(scores) if scores else None
        return EvalResult(
            metric_name=self.name,
            overall_score=overall,
            overall_status=self._score(overall, threshold) if overall is not None else EvalStatus.NOT_EVALUATED,
            threshold=threshold,
            per_invocation_results=results,
        )

    @staticmethod
    def build_prompt(invocation: Invocation, expected_invocation: Invocation) -> str:
        """Build the comparison prompt for the judge."""
        return RESPONSE_MATCH_PROMPT.format(
            prompt=invocation.user_content,
            response=invocation.final_response or "",
            reference=expected_invocation.final_response or "",
        )


class HallucinationsMetric(Metric):
    """Groundedness: are the answer's claims supported by retrieved context?

    Two-step LLM process: segment → validate.  Like ResponseMatchMetric,
    this provides the prompts; the judge backend executes them.

    The metric can also accept pre-computed `judge_scores` mapping
    invocation_id → accuracy_score (0.0–1.0).
    """

    name = "hallucinations"

    def evaluate(
        self,
        invocations: list[Invocation],
        expected: list[Invocation] | None = None,
        *,
        threshold: float = 0.7,
        judge_scores: dict[str, float] | None = None,
        **params: Any,
    ) -> EvalResult:
        results: list[PerInvocationResult] = []
        for inv in invocations:
            score = (judge_scores or {}).get(inv.invocation_id)
            status = self._score(score, threshold) if score is not None else EvalStatus.NOT_EVALUATED
            results.append(PerInvocationResult(
                invocation_id=inv.invocation_id,
                score=score,
                status=status,
                detail=f"groundedness: {score}" if score is not None else "not evaluated",
            ))

        scores = [r.score for r in results if r.score is not None]
        overall = sum(scores) / len(scores) if scores else None
        return EvalResult(
            metric_name=self.name,
            overall_score=overall,
            overall_status=self._score(overall, threshold) if overall is not None else EvalStatus.NOT_EVALUATED,
            threshold=threshold,
            per_invocation_results=results,
        )

    @staticmethod
    def build_segmenter_prompt(response: str) -> str:
        return HALLUCINATIONS_SEGMENTER_PROMPT.format(response=response)

    @staticmethod
    def build_validator_prompt(context: str, sentences: str) -> str:
        return HALLUCINATIONS_VALIDATOR_PROMPT.format(context=context, sentences=sentences)

    @staticmethod
    def parse_sentences(text: str) -> list[str]:
        return re.findall(r"<sentence>(.*?)</sentence>", text, re.DOTALL)
