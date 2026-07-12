"""Regression gate — blocks merges when scores drop below baseline.

This is the agent equivalent of snapshot tests.  When you legitimately
improve the agent, RAISE the numbers in baseline.json to ratchet the
floor up — the suite gets stricter over time.

Usage:
    from eval_framework.gate import RegressionGate

    gate = RegressionGate("baseline.json")
    passed = gate.run(evaluator, dataset_dir="fixtures")
"""
from __future__ import annotations

import json
import os
from typing import Any

from .evaluator import Evaluator
from .models import EvalCase, EvalResult, EvalStatus


class RegressionGate:
    """Compares evaluation scores against committed baseline thresholds.

    If any metric falls below its floor, the gate fails and the merge
    should be blocked.

    Parameters:
        baseline_path:  path to baseline.json
    """

    def __init__(self, baseline_path: str):
        self.baseline_path = baseline_path
        self._baseline = self._load_baseline(baseline_path)

    @staticmethod
    def _load_baseline(path: str) -> dict[str, Any]:
        with open(path) as f:
            return json.load(f)

    def run(
        self,
        evaluator: Evaluator,
        dataset_dir: str | None = None,
        include_judge: bool = False,
    ) -> bool:
        """Run the regression gate.

        Returns True if all criteria pass, False if any regressed.
        Prints a results table.
        """
        from .dataset import load_dataset

        entries = list(self._baseline.get("datasets", []))
        if include_judge:
            entries += self._baseline.get("judge_datasets", [])

        print(f"Running regression gate over {len(entries)} dataset(s)...\n")
        all_results: list[tuple[str, bool, str]] = []

        for entry in entries:
            path = entry["path"]
            full_path = os.path.join(dataset_dir or os.path.dirname(self.baseline_path), path)

            try:
                eval_set = load_dataset(full_path)
            except Exception as e:
                all_results.append((path, False, f"load error: {e}"))
                continue

            # Build a fresh evaluator with the entry's metrics
            gate_eval = Evaluator(judge=evaluator._judge)
            for threshold_entry in entry.get("thresholds", []):
                gate_eval.add_metric(
                    threshold_entry["metric_name"],
                    threshold=threshold_entry["threshold"],
                    **threshold_entry.get("params", {}),
                )

            passed = True
            details = []
            for case in eval_set.eval_cases:
                results = gate_eval.evaluate(case)
                for r in results:
                    if r.overall_status == EvalStatus.FAILED:
                        passed = False
                        details.append(
                            f"{r.metric_name}: expected>={r.threshold}, got {r.overall_score}"
                        )

            status = "all criteria at/above baseline" if passed else "; ".join(details)
            all_results.append((path, passed, status))

        # Print results table
        width = max((len(p) for p, _, _ in all_results), default=10)
        print(f"\n{'DATASET':<{width}}  RESULT   DETAIL")
        print("-" * (width + 50))
        regressed = False
        for path, passed, detail in all_results:
            flag = "PASS" if passed else "FAIL"
            regressed = regressed or not passed
            print(f"{path:<{width}}  {flag}  {detail}")

        if regressed:
            print("\nREGRESSION DETECTED — at least one criterion fell below baseline.")
            return False
        print("\nNo regression — all criteria at or above baseline.")
        return True


def create_baseline_template(
    dataset_path: str,
    metric_name: str,
    threshold: float,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a baseline.json entry template."""
    entry = {
        "datasets": [
            {
                "path": dataset_path,
                "thresholds": [
                    {
                        "metric_name": metric_name,
                        "threshold": threshold,
                        "params": params or {},
                    }
                ],
            }
        ],
        "judge_datasets": [],
    }
    return entry
