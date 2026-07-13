"""Standalone evaluation framework for agentic AI systems.

Framework-agnostic alternative to Google ADK's evaluation stack.
No dependency on google.adk — uses only pydantic + httpx.

Quick start:
    from eval_framework import Evaluator, load_dataset, RegressionGate

    # Load a dataset
    eval_set = load_dataset("fixtures/kb_search.test.json")

    # Create evaluator with metrics
    evaluator = Evaluator()
    evaluator.add_metric("trajectory", target_agent="kb_agent", search_tool="search_article")

    # Evaluate
    results = evaluator.evaluate(eval_set.eval_cases[0])
    summary = Evaluator.aggregate_results(results)
    print(summary)

    # Regression gate
    gate = RegressionGate("baseline.json")
    gate.run(evaluator, dataset_dir="fixtures")

Metrics:
    trajectory       – did agent route to the right sub-agent and call the right tool?
    retrieval        – did search tools return non-empty context?
    tool_count       – did agent use between min and max tool calls?
    response_match   – LLM-as-judge semantic match to reference answer
    hallucinations   – LLM-as-judge groundedness (are claims supported by context?)

LLM Judge backends:
    DatabricksJudge  – uses Databricks Foundation Model APIs
    OpenAIJudge      – uses OpenAI-compatible chat completions API
"""
from __future__ import annotations

from .dataset import load_baseline, load_dataset
from .evaluator import Evaluator
from .gate import RegressionGate
from .judge import DatabricksJudge, JudgeBackend, OpenAIJudge
from .metrics import (
    HallucinationsMetric,
    Metric,
    RetrievalMetric,
    ResponseMatchMetric,
    ToolCountMetric,
    TrajectoryMetric,
)
from .models import (
    BaselineEntry,
    EvalCase,
    EvalResult,
    EvalSet,
    EvalStatus,
    Invocation,
    IntermediateData,
    MetricThreshold,
    PerInvocationResult,
    ToolCall,
    ToolResponse,
)
from .registry import registry

__all__ = [
    # Core
    "Evaluator",
    "RegressionGate",
    "registry",
    # Data loading
    "load_dataset",
    "load_baseline",
    # Judge backends
    "JudgeBackend",
    "DatabricksJudge",
    "OpenAIJudge",
    # Metrics
    "Metric",
    "TrajectoryMetric",
    "RetrievalMetric",
    "ToolCountMetric",
    "ResponseMatchMetric",
    "HallucinationsMetric",
    # Models
    "Invocation",
    "IntermediateData",
    "ToolCall",
    "ToolResponse",
    "EvalCase",
    "EvalSet",
    "EvalResult",
    "EvalStatus",
    "PerInvocationResult",
    "BaselineEntry",
    "MetricThreshold",
]
