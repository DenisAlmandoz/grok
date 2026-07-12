"""Core data models for the evaluation framework.

Framework-agnostic equivalents of Google ADK's eval_case.py, evaluator.py,
and eval_metrics.py.  Uses only pydantic — no google.adk dependency.

Usage:
    from eval_framework.models import Invocation, EvalCase, EvalResult

An `Invocation` is a single user→agent turn: the user query, the agent's
final response, and the intermediate trajectory (tool calls + responses).

An `EvalCase` groups one or more invocations into a test scenario.

An `EvalResult` holds the score and status produced by a metric.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Eval status ──────────────────────────────────────────────────────────────

class EvalStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_EVALUATED = "not_evaluated"


# ── Trajectory data ──────────────────────────────────────────────────────────

class ToolCall(BaseModel):
    """A single tool/function call made by the agent."""
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    id: Optional[str] = None


class ToolResponse(BaseModel):
    """A tool/function response returned to the agent."""
    name: str
    response: Any = None
    id: Optional[str] = None


class IntermediateData(BaseModel):
    """The trajectory between user query and final response.

    Mirrors ADK's IntermediateData / InvocationEvents but without
    google.genai types — plain dicts/strings instead.
    """
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_responses: list[ToolResponse] = Field(default_factory=list)


# ── Invocation ───────────────────────────────────────────────────────────────

class Invocation(BaseModel):
    """A single user→agent turn with trajectory.

    This is the atomic unit that metrics evaluate.  It contains:
    - `user_content`: the user's query (plain text)
    - `final_response`: the agent's answer (plain text)
    - `intermediate_data`: tool calls and responses (the trajectory)
    """
    invocation_id: str = ""
    user_content: str
    final_response: Optional[str] = None
    intermediate_data: Optional[IntermediateData] = None


# ── Eval case ────────────────────────────────────────────────────────────────

class EvalCase(BaseModel):
    """A test scenario: one or more invocations with expected behavior.

    Mirrors ADK's EvalCase. The `conversation` list holds the invocations.
    For single-turn evals there's exactly one invocation.
    """
    eval_id: str
    conversation: list[Invocation] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Metric results ───────────────────────────────────────────────────────────

class PerInvocationResult(BaseModel):
    """Score for a single invocation from a single metric."""
    invocation_id: str = ""
    score: Optional[float] = None
    status: EvalStatus = EvalStatus.NOT_EVALUATED
    detail: str = ""


class EvalResult(BaseModel):
    """Aggregated result from one metric across all invocations in an eval case.

    Mirrors ADK's EvaluationResult.  `overall_score` is the mean of
    per-invocation scores.  `overall_status` is PASSED only if
    overall_score >= threshold.
    """
    metric_name: str
    overall_score: Optional[float] = None
    overall_status: EvalStatus = EvalStatus.NOT_EVALUATED
    threshold: Optional[float] = None
    per_invocation_results: list[PerInvocationResult] = Field(default_factory=list)


# ── Eval set (dataset) ──────────────────────────────────────────────────────

class EvalSet(BaseModel):
    """A collection of eval cases loaded from a JSON dataset file."""
    eval_set_id: str
    name: str = ""
    description: str = ""
    eval_cases: list[EvalCase] = Field(default_factory=list)


# ── Baseline / regression gate ──────────────────────────────────────────────

class MetricThreshold(BaseModel):
    """A single metric's threshold for the regression gate."""
    metric_name: str
    threshold: float
    params: dict[str, Any] = Field(default_factory=dict)


class BaselineEntry(BaseModel):
    """One dataset entry in baseline.json."""
    path: str
    thresholds: list[MetricThreshold] = Field(default_factory=list)
    num_runs: int = 1
