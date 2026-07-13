"""LLM-as-judge backend — pluggable judge model integration.

Provides `JudgeBackend` abstract base and concrete implementations for
Databricks Foundation Model APIs and OpenAI-compatible APIs.
The judge sends comparison prompts to a separate LLM and parses valid/invalid
responses.

Usage:
    from eval_framework.judge import DatabricksJudge, OpenAIJudge

    judge = DatabricksJudge(model="databricks-dbrx-instruct")
    scores = await judge.score_response_match(invocations, expected_invocations)

    judge = OpenAIJudge(model="gpt-4o", api_key=os.environ["OPENAI_API_KEY"])
    scores = await judge.score_response_match(invocations, expected_invocations)
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

from .models import Invocation


class JudgeBackend(ABC):
    """Abstract base for LLM judge backends."""

    @abstractmethod
    async def score_response_match(
        self,
        actual: list[Invocation],
        expected: list[Invocation],
        *,
        num_samples: int = 2,
    ) -> dict[str, float]:
        """Score each actual invocation against its expected counterpart.

        Returns a mapping of invocation_id → score (0.0 or 1.0).
        """
        ...

    @abstractmethod
    async def score_hallucinations(
        self,
        actual: list[Invocation],
        *,
        context_fn: Any = None,
    ) -> dict[str, float]:
        """Score groundedness of each invocation's response.

        Returns a mapping of invocation_id → accuracy_score (0.0–1.0).
        """
        ...


class DatabricksJudge(JudgeBackend):
    """Judge backend using Databricks Foundation Model APIs.

    Calls Databricks-hosted models (DBRX, Llama, Mixtral, etc.) via the
    ``/serving-endpoints/{model}/invocations`` endpoint.

    Parameters:
        model:      endpoint model name (e.g. "databricks-dbrx-instruct")
        host:       Databricks workspace URL (falls back to ``DATABRICKS_HOST`` env var)
        token:      PAT token (falls back to ``DATABRICKS_TOKEN`` env var)
        temperature: sampling temperature (default 0.0 for determinism)
    """

    def __init__(
        self,
        model: str = "databricks-dbrx-instruct",
        host: str | None = None,
        token: str | None = None,
        temperature: float = 0.0,
    ):
        import os

        self.model = model
        self.host = (host or os.environ.get("DATABRICKS_HOST", "")).rstrip("/")
        self.token = token or os.environ.get("DATABRICKS_TOKEN", "")
        self.temperature = temperature

    async def _call(self, prompt: str) -> str:
        """Make a chat completion call to Databricks serving endpoint."""
        import httpx

        url = f"{self.host}/serving-endpoints/{self.model}/invocations"
        headers = {"Authorization": f"Bearer {self.token}"}
        payload = {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    def _parse_valid_invalid(self, text: str) -> float | None:
        """Parse 'valid'/'invalid' from judge response JSON."""
        match = re.search(
            r'"is_the_agent_response_valid":\s*"?(valid|invalid|true|false)"?',
            text,
            re.IGNORECASE,
        )
        if not match:
            return None
        label = match.group(1).lower()
        if label in ("valid", "true"):
            return 1.0
        elif label in ("invalid", "false"):
            return 0.0
        return None

    async def score_response_match(
        self,
        actual: list[Invocation],
        expected: list[Invocation],
        *,
        num_samples: int = 2,
    ) -> dict[str, float]:
        from .metrics import ResponseMatchMetric

        scores: dict[str, float] = {}
        for act, exp in zip(actual, expected):
            prompt = ResponseMatchMetric.build_prompt(act, exp)
            votes: list[float] = []
            for _ in range(num_samples):
                try:
                    text = await self._call(prompt)
                    score = self._parse_valid_invalid(text)
                    if score is not None:
                        votes.append(score)
                except Exception:
                    continue
            # Majority vote
            if votes:
                scores[act.invocation_id] = 1.0 if sum(votes) > len(votes) / 2 else 0.0
        return scores

    async def score_hallucinations(
        self,
        actual: list[Invocation],
        *,
        context_fn: Any = None,
    ) -> dict[str, float]:
        from .metrics import HallucinationsMetric

        scores: dict[str, float] = {}
        for inv in actual:
            context = context_fn(inv) if context_fn else inv.user_content
            response_text = inv.final_response or ""
            try:
                # Step 1: segment
                seg_prompt = HallucinationsMetric.build_segmenter_prompt(response_text)
                seg_text = await self._call(seg_prompt)
                sentences = HallucinationsMetric.parse_sentences(seg_text)
                if not sentences:
                    continue

                # Step 2: validate
                sentences_str = "\n".join(
                    f"<sentence>{s}</sentence>" for s in sentences
                )
                val_prompt = HallucinationsMetric.build_validator_prompt(
                    context, sentences_str
                )
                val_text = await self._call(val_prompt)

                # Parse labels
                labels = re.findall(r"label:\s*(\w+)", val_text, re.IGNORECASE)
                positive = {"supported", "not_applicable"}
                if labels:
                    score = sum(1 for l in labels if l.lower() in positive) / len(labels)
                    scores[inv.invocation_id] = score
            except Exception:
                continue
        return scores


class OpenAIJudge(JudgeBackend):
    """Judge backend using OpenAI-compatible chat completions API.

    Works with OpenAI, Azure OpenAI, or any compatible API (Ollama, etc.).

    Parameters:
        model:      model name (e.g. "gpt-4o")
        api_key:    API key
        base_url:   custom API base URL (optional)
        temperature: sampling temperature (default 0.0 for determinism)
    """

    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: str | None = None,
        base_url: str | None = None,
        temperature: float = 0.0,
    ):
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.temperature = temperature

    async def _call(self, prompt: str) -> str:
        """Make a chat completion call."""
        import httpx

        url = (self.base_url or "https://api.openai.com/v1") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=payload, headers=headers, timeout=60)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    def _parse_valid_invalid(self, text: str) -> float | None:
        """Parse 'valid'/'invalid' from judge response JSON."""
        match = re.search(
            r'"is_the_agent_response_valid":\s*"?(valid|invalid|true|false)"?',
            text,
            re.IGNORECASE,
        )
        if not match:
            return None
        label = match.group(1).lower()
        if label in ("valid", "true"):
            return 1.0
        elif label in ("invalid", "false"):
            return 0.0
        return None

    async def score_response_match(
        self,
        actual: list[Invocation],
        expected: list[Invocation],
        *,
        num_samples: int = 2,
    ) -> dict[str, float]:
        from .metrics import ResponseMatchMetric

        scores: dict[str, float] = {}
        for act, exp in zip(actual, expected):
            prompt = ResponseMatchMetric.build_prompt(act, exp)
            votes: list[float] = []
            for _ in range(num_samples):
                try:
                    text = await self._call(prompt)
                    score = self._parse_valid_invalid(text)
                    if score is not None:
                        votes.append(score)
                except Exception:
                    continue
            # Majority vote
            if votes:
                scores[act.invocation_id] = 1.0 if sum(votes) > len(votes) / 2 else 0.0
        return scores

    async def score_hallucinations(
        self,
        actual: list[Invocation],
        *,
        context_fn: Any = None,
    ) -> dict[str, float]:
        from .metrics import HallucinationsMetric

        scores: dict[str, float] = {}
        for inv in actual:
            context = context_fn(inv) if context_fn else inv.user_content
            response_text = inv.final_response or ""
            try:
                # Step 1: segment
                seg_prompt = HallucinationsMetric.build_segmenter_prompt(response_text)
                seg_text = await self._call(seg_prompt)
                sentences = HallucinationsMetric.parse_sentences(seg_text)
                if not sentences:
                    continue

                # Step 2: validate
                sentences_str = "\n".join(
                    f"<sentence>{s}</sentence>" for s in sentences
                )
                val_prompt = HallucinationsMetric.build_validator_prompt(
                    context, sentences_str
                )
                val_text = await self._call(val_prompt)

                # Parse labels
                labels = re.findall(r"label:\s*(\w+)", val_text, re.IGNORECASE)
                positive = {"supported", "not_applicable"}
                if labels:
                    score = sum(1 for l in labels if l.lower() in positive) / len(labels)
                    scores[inv.invocation_id] = score
            except Exception:
                continue
        return scores
