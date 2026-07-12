"""Metric registry — maps metric names to classes.

Usage:
    from eval_framework.registry import registry
    from eval_framework.metrics import TrajectoryMetric

    registry.register("trajectory", TrajectoryMetric)
    metric_cls = registry.get("trajectory")
    metric = metric_cls()
"""
from __future__ import annotations

from typing import Any

from .metrics import Metric


class MetricRegistry:
    """A registry that maps metric names to their classes.

    Register custom metrics before evaluating:
        registry.register("my_metric", MyMetricClass)

    Built-in metrics are registered automatically on import.
    """

    def __init__(self) -> None:
        self._registry: dict[str, type[Metric]] = {}

    def register(self, name: str, metric_cls: type[Metric]) -> None:
        """Register a metric class under a name."""
        self._registry[name] = metric_cls

    def get(self, name: str) -> type[Metric]:
        """Get a metric class by name. Raises KeyError if not found."""
        if name not in self._registry:
            available = ", ".join(sorted(self._registry.keys()))
            raise KeyError(
                f"Metric '{name}' not found in registry. "
                f"Available: {available}"
            )
        return self._registry[name]

    def has(self, name: str) -> bool:
        return name in self._registry

    def list_metrics(self) -> list[str]:
        return sorted(self._registry.keys())

    def create(self, name: str, **params: Any) -> Metric:
        """Instantiate a metric by name with parameters."""
        return self.get(name)(**params)


# Global singleton
registry = MetricRegistry()


def _register_builtins() -> None:
    """Register all built-in metrics."""
    from .metrics import (
        HallucinationsMetric,
        RetrievalMetric,
        ResponseMatchMetric,
        ToolCountMetric,
        TrajectoryMetric,
    )

    registry.register("trajectory", TrajectoryMetric)
    registry.register("retrieval", RetrievalMetric)
    registry.register("tool_count", ToolCountMetric)
    registry.register("response_match", ResponseMatchMetric)
    registry.register("hallucinations", HallucinationsMetric)


_register_builtins()
