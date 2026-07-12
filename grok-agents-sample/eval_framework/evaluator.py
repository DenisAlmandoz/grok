"""Main evaluator — orchestrates metric evaluation against eval cases.

Usage:
    from eval_framework.evaluator import Evaluator
    from eval_framework.metrics import TrajectoryMetric

    evaluator = Evaluator()
    # Add metrics to run
    evaluator.add_metric("trajectory", target_agent="kb_agent", search_tool="search_article")
    # Evaluate an eval case
    results = evaluator.evaluate(eval_case)
"""
from __future__ import annotations

from typing import Any

from .judge import JudgeBackend
from .metrics import Metric
from .models import EvalCase, EvalResult, EvalStatus, Invocation
from .registry import registry


class MetricConfig:
    """A metric with its parameters, ready to evaluate."""

    def __init__(self, metric: Metric, params: dict[str, Any]):
        self.metric = metric
        self.params = params

    @property
    def name(self) -> str:
        return self.metric.name


class Evaluator:
    """Runs a set of metrics against eval cases.

    The evaluator holds a list of metric configurations.  When you call
    `evaluate(eval_case)`, it runs each metric on the case's invocations
    and collects the results.

    For LLM-as-judge metrics, pass a `JudgeBackend` to `set_judge()`.
    """

    def __init__(self, judge: JudgeBackend | None = None):
        self._metrics: list[MetricConfig] = []
        self._judge = judge

    def set_judge(self, judge: JudgeBackend) -> None:
        """Set the LLM judge backend for response_match / hallucinations."""
        self._judge = judge

    def add_metric(self, name: str, **params: Any) -> None:
        """Add a metric by name with parameters.

        The metric is resolved from the registry.  Built-in names:
          "trajectory", "retrieval", "tool_count", "response_match", "hallucinations"
        """
        metric = registry.create(name)
        self._metrics.append(MetricConfig(metric, params))

    def add_custom_metric(self, metric: Metric, **params: Any) -> None:
        """Add a custom metric instance directly."""
        self._metrics.append(MetricConfig(metric, params))

    def evaluate(self, eval_case: EvalCase) -> list[EvalResult]:
        """Run all configured metrics on an eval case.

        Returns a list of EvalResult, one per metric.
        """
        invocations = eval_case.conversation
        results: list[EvalResult] = []

        for mc in self._metrics:
            params = dict(mc.params)

            # For judge metrics, inject scores from the judge backend
            if mc.name == "response_match" and self._judge:
                expected = self._get_expected(invocations, eval_case)
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        # We're inside an async context — use the loop
                        scores = loop.run_until_complete(
                            self._judge.score_response_match(invocations, expected, **{k: v for k, v in params.items() if k in ("num_samples",)})
                        )
                    else:
                        scores = loop.run_until_complete(
                            self._judge.score_response_match(invocations, expected, **{k: v for k, v in params.items() if k in ("num_samples",)})
                        )
                except RuntimeError:
                    scores = {}
                params["judge_scores"] = scores

            elif mc.name == "hallucinations" and self._judge:
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        scores = loop.run_until_complete(
                            self._judge.score_hallucinations(invocations)
                        )
                    else:
                        scores = loop.run_until_complete(
                            self._judge.score_hallucinations(invocations)
                        )
                except RuntimeError:
                    scores = {}
                params["judge_scores"] = scores

            result = mc.metric.evaluate(invocations, **params)
            results.append(result)

        return results

    def evaluate_all(self, eval_cases: list[EvalCase]) -> dict[str, list[EvalResult]]:
        """Evaluate multiple eval cases. Returns results keyed by eval_id."""
        all_results: dict[str, list[EvalResult]] = {}
        for case in eval_cases:
            all_results[case.eval_id] = self.evaluate(case)
        return all_results

    @staticmethod
    def _get_expected(
        actual: list[Invocation], eval_case: EvalCase
    ) -> list[Invocation]:
        """Get expected invocations from the eval case's conversation.

        If the eval case has expected responses in its conversation, use those.
        Otherwise return the actual invocations (no reference to compare against).
        """
        if eval_case.conversation and len(eval_case.conversation) == len(actual):
            return eval_case.conversation
        return actual

    @staticmethod
    def aggregate_results(
        results: list[EvalResult],
    ) -> dict[str, Any]:
        """Aggregate results from multiple metrics into a summary dict.

        Returns:
            {
                "overall_status": "passed" | "failed",
                "metrics": {
                    "trajectory": {"score": 1.0, "status": "passed"},
                    "response_match": {"score": 0.75, "status": "passed"},
                    ...
                }
            }
        """
        summary: dict[str, Any] = {"metrics": {}}
        all_passed = True
        for r in results:
            status_str = r.overall_status.value if r.overall_status else "not_evaluated"
            summary["metrics"][r.metric_name] = {
                "score": r.overall_score,
                "status": status_str,
                "threshold": r.threshold,
            }
            if r.overall_status == EvalStatus.FAILED:
                all_passed = False
        summary["overall_status"] = "passed" if all_passed else "failed"
        return summary
