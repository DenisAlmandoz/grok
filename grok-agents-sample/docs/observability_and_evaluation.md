# Telemetry & Evaluation: Observability, Offline Testing, and CI/CD Gating

This guide provides a comprehensive reference for the telemetry and evaluation systems of the multi-agent RAG system. It covers the architectural concepts of tracing (observability), the theoretical foundations of evaluation, and the step-by-step developer setup for running offline test suites and regression gates.

---

## 🧭 Table of Contents
*   [Part I: Observability & Telemetry (Theory & Design)](#part-i-observability--telemetry-theory--design)
    *   [1. The Telemetry Stack (OTel, OTLP & OpenInference)](#1-the-telemetry-stack-otel-otlp--openinference)
    *   [2. Visualizing Telemetry: Phoenix, Langfuse, & Cloud Trace](#2-visualizing-telemetry-phoenix-langfuse--cloud-trace)
    *   [3. Implementation in Code](#3-implementation-in-code)
    *   [4. Observability Glossary](#4-observability-glossary)
*   [Part II: Evaluation Concepts & Gating Theory](#part-ii-evaluation-concepts--gating-theory)
    *   [1. The Offline-Online Evaluation Loop](#1-the-offline-online-evaluation-loop)
    *   [2. The Three Layers of Agent Evaluation](#2-the-three-layers-of-agent-evaluation)
    *   [3. Evaluation Glossary](#3-evaluation-glossary)
*   [Part III: The Local Evaluation Suite Walkthrough](#part-iii-the-local-evaluation-suite-walkthrough)
    *   [1. Workspace Directory Layout](#1-workspace-directory-layout)
    *   [2. Setup & Prerequisites](#2-setup--prerequisites)
    *   [3. Evaluation Run Execution](#3-evaluation-run-execution)
    *   [4. Test File Schema (.test.json)](#4-test-file-schema-testjson)
    *   [5. The Regression Gate (Score Floors & Ratcheting)](#5-the-regression-gate-score-floors--ratcheting)

---

# Part I: Observability & Telemetry (Theory & Design)

Observability allows developers to inspect the inner workings of an agentic system: identifying which sub-agent was called, what context was retrieved, how long each step took, and where errors occurred.

### 🎯 The One-Sentence Mental Model
> Your agent emits **spans**; **OpenInference** creates them; **OTLP** ships them; a **backend** displays them as a **trace**.

```
┌─────────────┐        ┌────────────────┐        ┌───────┐        ┌─────────────────┐
│ Agent Code  │ ─────> │ OpenInference  │ ─────> │ OTLP  │ ─────> │ Phoenix/Langfuse│
│ (emits work)│        │ (formats spans)│        │(ships)│        │(visualize trace)│
└─────────────┘        └────────────────┘        └───────┘        └─────────────────┘
```

---

## 1. The Telemetry Stack (OTel, OTLP & OpenInference)

To make an application observable, developers historically had to integrate proprietary SDKs. **OpenTelemetry** solves this by standardizing the collection of traces, metrics, and logs.

1.  **OpenTelemetry (OTel):** A vendor-neutral open standard for collecting telemetry, governed by the Cloud Native Computing Foundation (CNCF). Because OTel is open-source and standard-based, it ensures that your instrumentation is portable and can target any visualization backend without code changes.
2.  **Span & Trace (Data Model):**
    *   A **span** represents a single unit of work (e.g., an agent step, a tool call, or a database query) with start/end times and key-value attributes.
    *   A **trace** is a tree of spans representing the lifetime of a single request (e.g., `supervisor` $\rightarrow$ `transfer_to_agent` $\rightarrow$ `search_article` $\rightarrow$ `synthesis`).
3.  **OTLP (OpenTelemetry Protocol):** The standard wire protocol (built on gRPC or HTTP) used to deliver packaged spans to a collector or visualization backend.
4.  **OpenInference:** Plain OTel handles standard web APIs but lacks the semantics for LLM operations. OpenInference extends OTel with metadata conventions for agents (e.g., tracking token usage, prompts, completions, and routing choices).

---

## 2. Visualizing Telemetry: Phoenix, Langfuse, & Cloud Trace

The same standardized OTel spans can be delivered to different backends depending on the environment:

*   **Generic APM (e.g., Google Cloud Trace):** Focuses on the span waterfall, latency, and system infrastructure. Great for debugging response-time bottlenecks.
*   **LLM-Native Backends (e.g., Phoenix, Langfuse):** Displays standard traces alongside prompt/response inspection, token cost tracking, dataset ingestion, and LLM-as-a-judge scorers.
    *   **Phoenix (Arize):** An ephemeral, containerized local UI ideal for fast, free debugging on a developer's machine.
    *   **Langfuse:** A hosted, persistent backend ideal for production monitoring, team collaboration, and historical logging.

---

## 3. Implementation in Code

The system uses configuration parameters to dynamically swap backends without touching agent logic:

*   **Local Development:** Tracing is exported via raw **OTLP** over the network to the Phoenix container (UI at `http://localhost:6006`).
*   **Production Deployment:** Tracing is exported via the **Langfuse SDK** directly to Langfuse servers (using encrypted Secret Manager keys) for lower latency and persistent dashboarding.

> [!IMPORTANT]
> **Data Privacy:** Full prompt and response text can be redacted from traces in production environments by toggling `OPENINFERENCE_HIDE_INPUTS=true` and `OPENINFERENCE_HIDE_OUTPUTS=true`.

---

## 4. Observability Glossary

| Term | Definition |
|---|---|
| **OpenTelemetry (OTel)** | Industry standard for traces, metrics, and logs. |
| **Span** | A single execution step (e.g. tool execution, model inference). |
| **Trace** | A directed acyclic graph (tree) of spans representing a single request execution. |
| **OTLP** | The standardized wire protocol that carries telemetry payload. |
| **Exporter** | The runtime hook that packages and pushes spans to a receiver. |
| **OpenInference** | Auto-instrumentation standard optimized for LLMs and agentic flows. |

---

# Part II: Evaluation Concepts & Gating Theory

Evaluation is the process of scoring agent actions to ensure they behave reliably. We split evaluation along two axes: **Process vs. Outcome** and **Offline vs. Online**.

```
                        OFFLINE (CI / Git)                ONLINE (Production)
                  ┌───────────────────────────────┬───────────────────────────────┐
   PROCESS        │ Deterministic Trajectory Gate │ Context Relevance             │
   (Tool Path)    │ (tool names: free and fast)   │ (live tool spans)             │
                  ├───────────────────────────────┼───────────────────────────────┤
   OUTCOME        │ LLM-as-a-Judge vs Reference   │ User Feedback / Cost/Latency  │
   (Response)     │ (groundedness, semantic)      │ Sampling                      │
                  └───────────────────────────────┴───────────────────────────────┘
```

---

## 1. The Offline-Online Evaluation Loop

*   **Offline Evaluation (Gating):** Runs fixed test cases against a known "golden" answer key *before* code is deployed. This acts as a CI/CD build gate.
*   **Online Evaluation (Monitoring):** Scores real production sessions using **reference-free** metrics *after* deployment.
*   **The Ingestion Flywheel:** When online evaluation detects a low-scoring query in production, a developer reviews the trace, curates the correct reference response, adds it to the offline test dataset, and locks in that behavior forever.

---

## 2. The Three Layers of Agent Evaluation

To evaluate an agent thoroughly, we inspect three distinct layers:

1.  **Process (Deterministic Trajectory):** Asserts that the supervisor routed to the correct specialist agent and called the correct tool names. This requires no LLM judge, is completely free, runs in milliseconds, and is stable enough to gate every commit.
2.  **Retrieval (deterministic context evaluation):** Inspects the data returned by search queries (e.g., verifying that a search actually retrieved context blocks). This is free and evaluates retrieval health before checking the LLM synthesis.
3.  **Answer Quality (LLM-as-a-Judge):** Uses a second, independent LLM (e.g. Gemini) to evaluate the output against a golden reference.
    *   **Semantic Correctness (`final_response_match_v2`):** Asserts that the agent's output has the same meaning as the golden reference, ignoring variations in wording.
    *   **Groundedness (`hallucinations_v1`):** Asserts that every claim made in the agent's answer is directly supported by the retrieved context.

---

## 3. Evaluation Glossary

| Term | Definition |
|---|---|
| **Offline Eval** | Evaluating fixed golden datasets before code merges (CI gate). |
| **Online Eval** | Sampling and scoring real-time production traffic (reference-free). |
| **Reference-Based** | Metrics requiring a curated "golden answer" to score correctness. |
| **Reference-Free** | Metrics evaluated solely on the prompt and retrieved context (can run online). |
| **Regression Gate** | Build script that blocks merging if scores drop below a committed baseline. |
| **LLM-as-a-Judge** | Using an independent LLM to score semantic answer quality to stay objective. |

---

# Part III: The Local Evaluation Suite Walkthrough

The evaluation suite runs on your **host machine** (not inside Docker) inside an isolated Python virtual environment, reaching containerized databases via port mapping.

---

## 1. Workspace Directory Layout

```
eval/
├── research_assistant/        # Re-exports the production agent.py to sys.path for testing
├── fixtures/                  # Deterministic test cases (KB search route validations)
├── fixtures_web/              # Web routing test cases (routing to web search agent)
├── fixtures_judge/            # Golden QA eval cases evaluated by the Gemini LLM-judge
├── conftest.py                # Pytest configuration, skip guards, and initialization
├── test_fast.py              # Pytest file containing process/routing validations
├── test_judge.py             # Pytest file containing LLM-judge assertions
├── baseline.json             # Benchmark score floor definitions
└── compare_to_baseline.py    # Gated execution script comparing new runs to baseline.json
```

---

## 2. Setup & Prerequisites

Running tests requires access to a running MCP sidecar and Qdrant database. Start the local stack first:

```bash
# Spin up Qdrant database, run ingestion job, and start the MCP sidecar
make up
```

Next, configure your test environment on your host machine using `uv` (installs dependencies into `./.venv`):

```bash
make eval-deps
```

Ensure your environment variables are configured (either by sourcing `.env` or letting the `Makefile` auto-load them):
*   `COHERE_API_KEY`: Required for executing the agent.
*   `EXAAI_API_KEY`: Required for testing the web-search agent route.
*   `GOOGLE_API_KEY`: Required for executing LLM-judge tests (Gemini).

---

## 3. Evaluation Run Execution

### Run Pytest Assertions
To execute the fast, deterministic routing test suite:
```bash
make eval
```

To run the LLM-judge suite (requires `GOOGLE_API_KEY`):
```bash
make eval-judge
```

### Run Baseline Regression Gates
To execute the regression gate script and fail the build if scores drop below `baseline.json`:
```bash
make gate
```
To run the regression gate including Gemini-judge datasets:
```bash
make gate-judge
```

---

## 4. Test File Schema (`.test.json`)

Test cases are structured as JSON files matching ADK schemas:
```json
{
  "eval_set_id": "kb_search_set",
  "name": "kb_search",
  "eval_cases": [{
    "eval_id": "kb_delegate_search_answer",
    "conversation": [{
      "user_content": { "parts": [{ "text": "What was the US-China AI gap?" }], "role": "user" },
      "final_response": { "parts": [{ "text": "US leads in frontier models..." }], "role": "model" },
      "intermediate_data": {
        "tool_uses": [
          { "name": "transfer_to_agent", "args": { "agent_name": "kb_agent" } },
          { "name": "search_article", "args": { "query": "US China AI gap" } }
        ]
      }
    }]
  }]
}
```

---

## 5. The Regression Gate (Score Floors & Ratcheting)

The [`eval/baseline.json`](../eval/baseline.json) file acts as the benchmark repository gate:

```json
{
  "datasets": [
    {
      "path": "fixtures/kb_search.test.json",
      "criteria": {
        "delegated_and_retrieved": 1.0
      }
    }
  ]
}
```

### Script Execution Logic
When `compare_to_baseline.py` is invoked:
1.  It copy-pastes the test cases into a temporary workspace.
2.  It runs evaluations using `AgentEvaluator.evaluate`.
3.  If any metric score falls below the score saved in `baseline.json`, the script prints a failure table and exits with code `1` — failing the CI pipeline and blocking deployments.

### Ratcheting the Baseline
If you optimize your agent (e.g. rewriting prompts or tool parameters) and raise its scores permanently, you must manually edit [`eval/baseline.json`](../eval/baseline.json) to reflect the new, higher baseline values. This is called **ratcheting the baseline**, establishing a higher quality floor that the agent must satisfy in all future builds.
