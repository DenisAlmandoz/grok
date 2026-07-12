"""Dataset loading and saving for evaluation.

Loads JSON files conforming to the eval set schema (compatible with
Google ADK's EvalSet format) into framework-agnostic models.

Usage:
    from eval_framework.dataset import load_dataset, load_baseline

    eval_set = load_dataset("fixtures/kb_search.test.json")
    baseline = load_baseline("baseline.json")
"""
from __future__ import annotations

import json
import os
from typing import Any

from .models import (
    BaselineEntry,
    EvalCase,
    EvalSet,
    Invocation,
    IntermediateData,
    MetricThreshold,
    ToolCall,
    ToolResponse,
)


def load_dataset(path: str) -> EvalSet:
    """Load an eval set from a JSON file.

    Supports two schemas:
    1. ADK format: eval_set_id + eval_cases with conversation[].user_content.parts[].text
    2. Simple format: eval_id + conversation[] with user_content as plain string
    """
    with open(path) as f:
        data = json.load(f)

    # Detect schema
    if "eval_set_id" in data:
        return _load_adk_format(data)
    elif "eval_id" in data:
        return _load_simple_format(data)
    else:
        # Try as a list of eval cases
        return EvalSet(
            eval_set_id=os.path.basename(path).replace(".json", ""),
            eval_cases=[_parse_eval_case(item) for item in data],
        )


def _load_adk_format(data: dict) -> EvalSet:
    """Load ADK-compatible eval set format."""
    eval_cases: list[EvalCase] = []
    for case in data.get("eval_cases", []):
        conversation: list[Invocation] = []
        for turn in case.get("conversation", []):
            inv = _parse_invocation(turn)
            conversation.append(inv)
        eval_cases.append(EvalCase(
            eval_id=case.get("eval_id", ""),
            conversation=conversation,
            metadata=case.get("session_input", {}),
        ))
    return EvalSet(
        eval_set_id=data.get("eval_set_id", ""),
        name=data.get("name", ""),
        description=data.get("description", ""),
        eval_cases=eval_cases,
    )


def _load_simple_format(data: dict) -> EvalSet:
    """Load a simple format where eval_id is the top-level key."""
    conversation: list[Invocation] = []
    for turn in data.get("conversation", []):
        inv = _parse_invocation(turn)
        conversation.append(inv)
    return EvalSet(
        eval_set_id=data.get("eval_id", ""),
        eval_cases=[
            EvalCase(
                eval_id=data.get("eval_id", ""),
                conversation=conversation,
            )
        ],
    )


def _parse_eval_case(data: dict) -> EvalCase:
    """Parse a single eval case from a dict."""
    conversation: list[Invocation] = []
    for turn in data.get("conversation", []):
        inv = _parse_invocation(turn)
        conversation.append(inv)
    return EvalCase(
        eval_id=data.get("eval_id", ""),
        conversation=conversation,
        metadata=data.get("metadata", {}),
    )


def _parse_invocation(turn: dict) -> Invocation:
    """Parse an invocation from a dict.

    Handles both ADK format (user_content.parts[].text) and simple format
    (user_content as plain string).
    """
    user_content = _extract_text(turn.get("user_content", ""))
    final_response = _extract_text(turn.get("final_response", ""))

    # Parse intermediate_data
    intermediate = None
    id_data = turn.get("intermediate_data")
    if id_data:
        tool_calls: list[ToolCall] = []
        tool_responses: list[ToolResponse] = []

        for tc in id_data.get("tool_uses", id_data.get("tool_calls", [])):
            if isinstance(tc, dict):
                tool_calls.append(ToolCall(
                    name=tc.get("name", ""),
                    args=tc.get("args", {}),
                    id=tc.get("id"),
                ))
            elif hasattr(tc, "name"):
                tool_calls.append(ToolCall(
                    name=tc.name,
                    args=getattr(tc, "args", {}),
                    id=getattr(tc, "id", None),
                ))

        for tr in id_data.get("tool_responses", id_data.get("intermediate_responses", [])):
            if isinstance(tr, dict):
                tool_responses.append(ToolResponse(
                    name=tr.get("name", ""),
                    response=tr.get("response"),
                    id=tr.get("id"),
                ))

        # Also handle InvocationEvents format
        for ev in id_data.get("invocation_events", []):
            content = ev.get("content", {})
            parts = content.get("parts", []) if isinstance(content, dict) else []
            for part in parts:
                if isinstance(part, dict):
                    if "function_call" in part:
                        fc = part["function_call"]
                        tool_calls.append(ToolCall(
                            name=fc.get("name", ""),
                            args=fc.get("args", {}),
                            id=fc.get("id"),
                        ))
                    if "function_response" in part:
                        fr = part["function_response"]
                        tool_responses.append(ToolResponse(
                            name=fr.get("name", ""),
                            response=fr.get("response"),
                            id=fr.get("id"),
                        ))

        intermediate = IntermediateData(
            tool_calls=tool_calls,
            tool_responses=tool_responses,
        )

    return Invocation(
        invocation_id=turn.get("invocation_id", ""),
        user_content=user_content,
        final_response=final_response,
        intermediate_data=intermediate,
    )


def _extract_text(content: Any) -> str:
    """Extract text from ADK Content or plain string."""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        parts = content.get("parts", [])
        texts = [p.get("text", "") for p in parts if isinstance(p, dict) and "text" in p]
        return "\n".join(texts)
    return ""


def load_baseline(path: str) -> list[BaselineEntry]:
    """Load baseline.json into structured BaselineEntry objects."""
    with open(path) as f:
        data = json.load(f)

    entries: list[BaselineEntry] = []
    for ds in data.get("datasets", []):
        thresholds: list[MetricThreshold] = []
        for name, value in ds.get("criteria", {}).items():
            if isinstance(value, dict):
                thresholds.append(MetricThreshold(
                    metric_name=name,
                    threshold=value.get("threshold", 0.0),
                    params={k: v for k, v in value.items() if k != "threshold"},
                ))
            else:
                thresholds.append(MetricThreshold(
                    metric_name=name,
                    threshold=float(value),
                ))
        entries.append(BaselineEntry(
            path=ds["path"],
            thresholds=thresholds,
            num_runs=ds.get("num_runs", 1),
        ))

    for ds in data.get("judge_datasets", []):
        thresholds: list[MetricThreshold] = []
        for name, value in ds.get("criteria", {}).items():
            if isinstance(value, dict):
                thresholds.append(MetricThreshold(
                    metric_name=name,
                    threshold=value.get("threshold", 0.0),
                    params={k: v for k, v in value.items() if k != "threshold"},
                ))
            else:
                thresholds.append(MetricThreshold(
                    metric_name=name,
                    threshold=float(value),
                ))
        entries.append(BaselineEntry(
            path=ds["path"],
            thresholds=thresholds,
            num_runs=ds.get("num_runs", 1),
        ))

    return entries
