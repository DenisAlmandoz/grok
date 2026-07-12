# Multi-Agent RAG System: Production Template

This repository contains a production-grade, highly portable template for building, testing, and deploying a multi-agent **Retrieval-Augmented Generation (RAG)** assistant. 

The system leverages a **supervisor-specialist** architecture with containerized databases, end-to-end OpenTelemetry tracing, offline evaluation gating, and automated Continuous Integration & Deployment (CI/CD) pipelines.

---

## 🏗️ System Architecture

The deployed service runs as a single service containing two container images sharing a network:

*   **agent:** A FastAPI service running the supervisor agent (`general_assistant`) which dynamically delegates tasks to **`kb_agent`** (local knowledge retriever) or **`web_search_agent`** (real-time web search).
*   **mcp:** A context-search sidecar serving document lookups over Qdrant using the **Model Context Protocol (MCP)** over Streamable HTTP.
*   **Databases:** Integrates with local databases (**Qdrant** for vector storage, **PostgreSQL** for session states) which automatically map to cloud equivalents (**Qdrant Cloud** and **Google Cloud SQL**) in production.

---

## 📂 Repository Layout

```
├── agent/                         # FastAPI service containing the agent logic
│   ├── Dockerfile                 # uv-based multi-stage container build
│   ├── main.py                    # API endpoints, session config, and dev UI
│   ├── pyproject.toml             # Python package dependencies & tool settings
│   └── src/
│       ├── agent.py               # Supervisor and specialist agent routing rules
│       ├── exa_tool.py            # Web search capability integration via Exa
│       └── observability.py       # OpenTelemetry tracer & OpenInference auto-hooks
├── mcp/                           # Model Context Protocol Streamable-HTTP server
│   ├── Dockerfile                 # MCP container specification
│   ├── main.py                    # Server entrypoint and search tool definitions
│   ├── pyproject.toml             # MCP package dependency metadata
│   └── src/
│       ├── embeddings/            # Cohere embeddings generation service
│       └── vectordb/              # Local & Cloud Qdrant client connection logic
├── ingestion/                     # One-shot database document loader
│   ├── Dockerfile                 # Ingestion runner runtime wrapper
│   ├── main.py                    # PDF extraction, embedding, and Qdrant uploader
│   ├── pyproject.toml             # PDF parser and Qdrant client dependencies
│   └── files/                     # Directory containing source PDFs and corpus definitions
├── eval/                          # Automated evaluation and quality regression suite
│   ├── _envload.py                # Host process .env configuration variables injector
│   ├── baseline.json              # Committed score floors for regression validation
│   ├── compare_to_baseline.py     # Main gating script that asserts benchmark targets
│   ├── conftest.py                # Pytest global fixtures, flags, and skip guards
│   ├── test_fast.py               # Cheap, deterministic routing logic validation tests
│   ├── test_judge.py              # LLM-as-a-judge (Gemini) answer quality test suites
│   ├── trajectory_metrics.py      # Custom metrics asserting tool execution routes
│   ├── fixtures/                  # Ground-truth data for Knowledge Base test runs
│   ├── fixtures_web/              # Ground-truth data for open web search test runs
│   └── fixtures_judge/            # Curated golden sets for LLM correctness checking
├── docs/                          # Deep-dive system documentation and manuals
│   ├── local_deployment.md        # Local stack startup, Phoenix tracing, and CLI guides
│   ├── local_deployment_powershell.md # Local guide customized for Windows PowerShell
│   ├── gcp_deployment.md          # Cloud Run setup, secret manager, & Langfuse guides
│   ├── gcp_deployment_powershell.md # Cloud guide customized for Windows PowerShell
│   ├── observability_and_evaluation.md # OpenTelemetry protocols & testing manuals
│   └── cicd_and_deployment.md     # Git branch workflows & GitHub Actions CI/CD guide
├── .env.example                   # Template configuration file for credentials and keys
├── Makefile                       # Developer workflow command shortcuts
├── docker-compose.yml             # Orchestration settings for local DBs and sidecars
├── service.yaml.template          # Google Cloud Run service template declaration
└── pytest.ini                     # Pytest testing environment parameters
```

---

## 📖 Documentation Roadmap

To get started with local development, cloud deployment, telemetry, or automation, refer to the corresponding guides in the `docs/` folder:

1.  **🚀 [Local Stack & Tracing Guide](docs/local_deployment.md) (Bash/zsh) | [PowerShell Edition](docs/local_deployment_powershell.md):** Learn how to spin up databases, access the visual `/dev-ui` workspace on your laptop, configure local **Arize Phoenix** tracing, and clean up.
2.  **☁️ [Production GCP Deployment Guide](docs/gcp_deployment.md) (Bash/zsh) | [PowerShell Edition](docs/gcp_deployment_powershell.md):** Steps to configure GCP APIs, compile container images using Cloud Build, configure Secret Manager, bind Cloud SQL, deploy the two-container service to Cloud Run, and set up **Langfuse** online evaluators.
3.  **📊 [Telemetry & Evaluation Architecture Manual](docs/observability_and_evaluation.md):** Deep-dive on OpenTelemetry (OTel), OpenInference conventions, setting up offline evaluation metrics, and managing the baseline quality gate.
4.  **🤖 [CI/CD & Deployment Automation Guide](docs/cicd_and_deployment.md):** How to structure git branch workflows, protect production code, map repository secrets, and configure the GitHub Actions automated test-and-deploy pipeline.

---

## ⚡ Quick Start (Local Development)

Prepare your environment file:
```bash
cp .env.example .env
# edit .env and configure your Cohere, Exa, and Gemini keys
```

Load your environment:
```bash
set -a; source .env; set +a
```

Start the application database stack:
```bash
make up
```
*Your local visual chat workspace is now reachable at `http://localhost:8080/dev-ui`, and Phoenix traces are visualizable at `http://localhost:6006`.*

Run the deterministic test suite:
```bash
make eval-deps    # once: creates host python venv
make eval         # executes Pytest assertions on routing logic
make gate         # executes compare_to_baseline.py against score baselines
```
