"""Shared pytest setup for the standalone eval_framework tests.

No ADK dependency.  Provides skip-guards and fixture paths so the suite
degrades cleanly when a dependency is missing.
"""
import os
import socket
from urllib.parse import urlparse

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(_HERE, "fixtures")


# ── Skip guards ──────────────────────────────────────────────────────────────

def _mcp_reachable() -> bool:
    """True if something is listening on the MCP_SERVER_URL host:port."""
    url = os.environ.get("MCP_SERVER_URL", "http://localhost:3000/mcp")
    parsed = urlparse(url)
    host = parsed.hostname or "localhost"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


requires_cohere = pytest.mark.skipif(
    not os.environ.get("COHERE_API_KEY"),
    reason="COHERE_API_KEY not set — the agent model can't run.",
)

requires_mcp = pytest.mark.skipif(
    not _mcp_reachable(),
    reason="No MCP server reachable — run `docker compose up -d mcp qdrant` first.",
)

requires_exa = pytest.mark.skipif(
    not os.environ.get("EXAAI_API_KEY"),
    reason="EXAAI_API_KEY not set — the web_search_agent (Exa) can't run.",
)

requires_databricks_judge = pytest.mark.skipif(
    not os.environ.get("DATABRICKS_HOST"),
    reason="DATABRICKS_HOST not set — Databricks judge can't run.",
)

requires_openai_judge = pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set — OpenAI judge can't run.",
)


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def kb_dataset():
    """Load the KB search deterministic fixture."""
    from .dataset import load_dataset
    return load_dataset(os.path.join(FIXTURES, "kb_search.test.json"))


@pytest.fixture
def web_dataset():
    """Load the web search deterministic fixture."""
    from .dataset import load_dataset
    return load_dataset(os.path.join(FIXTURES, "web_search.test.json"))


@pytest.fixture
def report_qa_dataset():
    """Load the report QA judge fixture."""
    from .dataset import load_dataset
    return load_dataset(os.path.join(FIXTURES, "report_qa.evalset.json"))
