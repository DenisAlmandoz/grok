# Gated CI/CD Pipelines & Deployment Automation

This guide covers version control foundations, branching strategies, and configuring a gated Continuous Integration and Continuous Deployment (CI/CD) pipeline using GitHub Actions to deploy to Google Cloud Run.

---

## 🧭 Roadmap

### [Part I: Conceptual Architecture (Theory & Design)](#part-i-conceptual-architecture-theory--design)
0. [**🎯 Section 0: The Gated Deployment Workflow**](#-the-gated-deployment-workflow)
1. [**🌱 Section 1: Version Control & Collaboration Foundations**](#-section-1-version-control--collaboration-foundations) (Git & GitHub 101)
2. [**🧸 Section 2: Environment Parity & API Boundaries**](#-section-2-environment-parity--api-boundaries) (Local Sandbox vs. Production Cloud)
3. [**🧩 Section 3: Testing Architecture (Host vs. Container Virtualization)**](#-section-3-testing-architecture-host-vs-container-virtualization) (The "House & Garden" Analogy)
4. [**🐳 Section 4: Local Database Containerization**](#-section-4-local-database-containerization) (When & Why Docker is Required)
5. [**📈 Section 5: The Regression Gate**](#-section-5-the-regression-gate) (Baseline Benchmarks & Score Ratcheting)

### [Part II: Step-by-Step Implementation (Setup & Deployment)](#part-ii-step-by-step-implementation-setup--deployment)
6. [**💻 Section 6: Local Git Workspace Setup**](#-section-6-local-git-workspace-setup) (Installing and Configuring Git)
7. [**📦 Section 7: Remote Repository Synchronization**](#-section-7-remote-repository-synchronization) (Visual vs. Command Line Pushes)
8. [**📋 Section 8: Gated Pipeline Automation**](#-section-8-gated-pipeline-automation) (GitHub Actions CI/CD Setup)
9. [**⚠️ Troubleshooting FAQ**](#-troubleshooting-faq-for-students)

# Part I: Conceptual Architecture (Theory & Design)

Before writing configuration files, let's establish the mental models of how code versioning, service virtualization, and regression testing work in modern engineering.

---

## 🎯 Section 0: The Gated Deployment Workflow
What we are building is a **Continuous Integration & Continuous Deployment (CI/CD)** pipeline. The workflow operates under a strict quality gate:
1. Every time you push changes or open a Pull Request, GitHub automatically spins up a pipeline to run the evaluation suite.
2. If the new code performs **better than or equal** to our baseline quality scores, the gate passes and the code is automatically deployed to Google Cloud Run (Production).
3. If the new code causes the agent's performance to **regress (worse scores)**, the gate fails, the build halts, and **no deployment occurs** (retaining the stable version in production).

```mermaid
graph LR
    Start([Push Code to GitHub]) --> RunStack[1. Build Stack & run MCP/Qdrant containers]
    RunStack --> RunTests[2. Run Pytest Eval Suite]
    RunTests --> GateCheck{3. Compare Scores to Baseline.json}
    
    GateCheck -->|Pass: Score >= Baseline| Deploy[🚀 4. Redeploy New Agent to Google Cloud Run]
    GateCheck -->|Fail: Score < Baseline| Halt[🛑 4. Halt Build & Do Nothing]
    
    Deploy --> Done([Production Updated])
    Halt --> DoneUnchanged([Production Unchanged])

    %% Node Styling
    style Start fill:#f8f9fa,stroke:#6c757d,stroke-width:2px,color:#333333
    style RunStack fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style RunTests fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style GateCheck fill:#fef7e0,stroke:#fbbc05,stroke-width:2px,color:#b06000
    style Deploy fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style Halt fill:#fce8e6,stroke:#c5221f,stroke-width:2px,color:#c5221f
    style Done fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style DoneUnchanged fill:#fce8e6,stroke:#c5221f,stroke-width:2px,color:#c5221f
```

---

## 🌱 Section 1: Version Control & Collaboration Foundations


### 1. The Need for Version Control
In professional environments, files are constantly modified by multiple team members. Saving versions manually (e.g., `app_v1.py`, `app_v2_final.py`) leads to code loss, conflicts, and confusion. 
* **Version Control** is a system that records changes to files over time, allowing you to recall specific versions at any point. It acts as a time machine for your codebase.

### 2. Git vs. GitHub
* **Git:** A local, open-source command-line tool that runs on your computer. It monitors your project files and stores their change history inside a hidden `.git` folder.
* **GitHub:** A cloud-based development platform that does much more than just host Git repositories online. It wraps Git in a visual interface and offers a comprehensive suite of collaboration, automation, and security tools:
    * **Collaboration & Review:** Issues, Project Boards, Pull Requests, and Peer Reviews facilitate team coordination, task tracking, and inline code discussions.
    * **GitHub Actions (CI/CD):** A powerful automation engine that lets you build, test, and deploy code directly from the repository. Workflows are defined in YAML and run automatically on events like pushes, pull requests, or schedules (e.g., our regression testing and Cloud Run deployment pipeline).
    * **Security Scanning:** Automatically scans code for exposed API secrets, analyzes dependencies for vulnerabilities (Dependabot), and runs static application security testing (SAST).
    * **GitHub Container & Package Registry:** Natively hosts package dependencies (npm, PyPI) and Docker container images, simplifying the build-and-publish pipeline.
    * **Codespaces & Pages:** Spin up complete cloud-hosted development environments (VS Code in the browser) or publish static documentation and websites directly from your repository branches.

### 3. Branches, Commits, and Pull Requests
To ensure stable main code, developers write code in stages:
* **Commit:** A saved snapshot of local changes with a descriptive message (e.g., "Add search tool").
* **Branch:** An isolated copy of the repository. Developers create branches to safely write new features without affecting the live application.
* **Pull Request (PR):** A request to merge changes from a development branch back into the main branch.
* **Peer Review:** The review process where teammates read, test, and discuss code in a PR before approving it for production.

### 4. Professional Branching Structure (GitFlow / GitHub Flow)
In professional engineering teams, repositories follow a structured branch naming convention. This prevents developers from overwriting each other's work and establishes a clear pipeline for testing.

#### 🏛️ Permanent Branches
*   **`main` (Production):** Represents the live application. Code in this branch must be fully tested, verified, and always deployable. Deployments to production (e.g., Cloud Run) are triggered from merges to this branch.
*   **`develop` (Integration):** The staging area where all new features are merged and tested together before release. It is the working hub for the next release cycle.

#### 🛠️ Temporary Supporting Branches
Developers create short-lived branches for specific tasks, branched off `develop` (or `main` for emergency fixes) and prefixed by their purpose:
*   **`feature/*` (e.g., `feature/mcp-search-tool`):** Used for developing new agent capabilities, tools, or integrations. 
*   **`docs/*` (e.g., `docs/add-telemetry-guide`):** Used strictly for creating or updating documentation, manuals, or tutorials.
*   **`bugfix/*` or `debug/*` (e.g., `bugfix/rate-limit-retry`):** Used to address errors, failed test assertions, or issues discovered during development or QA.
*   **`hotfix/*` (e.g., `hotfix/critical-api-key-leak`):** An emergency branch created directly off `main` to address critical bugs in production. Once resolved, it is merged directly back into both `main` and `develop` to keep them synchronized.

#### 🗺️ Git Branching Timeline Diagram (Linear Flow)
The diagram below illustrates how permanent and temporary branches co-exist and merge over time. The horizontal lines represent the parallel branches, and the circles represent commits, with connecting lines showing how branches fork and merge back:

```mermaid
%%{init: { 'theme': 'default', 'themeVariables': {
    'git0': '#1a73e8',
    'git1': '#137333',
    'git2': '#fbbc05',
    'git3': '#c5221f'
}}}%%
gitGraph
    commit id: "Initial Commit" tag: "v1.0.0"
    branch develop
    checkout develop
    commit id: "Setup develop"
    branch feature/mcp-search-tool
    checkout feature/mcp-search-tool
    commit id: "Add search agent"
    checkout develop
    merge feature/mcp-search-tool id: "PR Merge"
    checkout main
    merge develop tag: "v1.1.0"
    branch hotfix/api-key-leak
    checkout hotfix/api-key-leak
    commit id: "Revoke credentials"
    checkout main
    merge hotfix/api-key-leak tag: "v1.1.1"
    checkout develop
    merge hotfix/api-key-leak id: "Sync hotfix"
```

---

## 🧸 Section 2: Environment Parity & API Boundaries

### 1. Local Sandbox vs. Production Stack
Software operates in different lifecycles:
* **Local Sandbox (Development):** A safe, isolated space (like your laptop or a temporary test environment) where code can fail without affecting users or incurring unnecessary costs.
* **Production Stack (Live Cloud):** The live system running 24/7 in the cloud (Google Cloud Run + Qdrant Cloud), serving real customers and utilizing paid cloud resources.

Here is how the local sandbox environment maps to the production cloud stack:

| Component / Layer | Local Sandbox (Development) | Production Stack (Live Cloud) |
| :--- | :--- | :--- |
| **Execution Environment** | Developer Laptop / GitHub Actions VM | **Google Cloud Run** (Serverless Container) |
| **Agent API Runtime** | Local FastAPI process (`localhost:8080`) | Cloud Run auto-scaling instances |
| **Vector DB (Knowledge)** | Local **Qdrant** Docker Container (`localhost:6333`) | **Qdrant Cloud** (Managed Cluster) |
| **Relational DB (Sessions)**| Local **PostgreSQL** Docker Container (`localhost:5432`) | **Google Cloud SQL** (PostgreSQL) |
| **Observability & Traces** | Local **Arize Phoenix** instance (`localhost:6006`) | **Langfuse** (Production Tracking Platform) |
| **External LLM APIs** | Cloud APIs via Trial API Keys (RPM restricted) | Cloud APIs via Production API Keys (No limits) |
| **Infrastructure Cost** | Free (Zero infrastructure cost) | Paid (Usage-based Google Cloud billing) |

### 2. API Boundaries in Testing
Why do local test runs still need internet connection and API keys (`COHERE_API_KEY`, `GOOGLE_API_KEY`)?
* Large Language Models (LLMs) like Cohere or Gemini require vast computing power that cannot fit on local testing machines.
* Therefore, the test runner executes the agent code locally but uses a secure network bridge (via API keys) to query the LLM brain in the cloud. This hybrid setup allows fast logic execution while maintaining access to AI capabilities.

---

## 🧩 Section 3: Testing Architecture (Host vs. Container Virtualization)

When running our tests, we use a hybrid testing architecture:

```mermaid
graph TB
    subgraph VM["🏡 GITHUB RUNNER VM (The Property)"]
        subgraph Host["🏠 THE HOUSE (Host Environment)"]
            Tests["Test Runner (pytest)"]
            Agent["Agent Code (Python Runtime)"]
            Tests --> Agent
        end

        subgraph Docker["🌳 THE GARDEN (Docker Containers)"]
            MCP["🐳 MCP Sidecar Container<br>(localhost:3000)"]
            Qdrant["🐳 Qdrant DB Container<br>(localhost:6333)"]
            MCP -->|Queries context| Qdrant
        end

        Agent -->|Calls search_article tool| MCP
    end

    %% Subgraph and Node Styling
    style VM fill:#f8f9fa,stroke:#6c757d,stroke-width:2px,color:#333
    style Host fill:#f1f3f4,stroke:#dadce0,stroke-width:2px,color:#333
    style Docker fill:#f1f3f4,stroke:#dadce0,stroke-width:2px,color:#333
    style Tests fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style Agent fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style MCP fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style Qdrant fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
```

### The Mental Model: The House & The Garden
* **The House (Host OS Process):** The test runner (`pytest`) and the Agent code run directly inside the host operating system's memory (your laptop or the GitHub runner VM). 
  * *Crucial Detail:* Even though `docker-compose.yml` defines an `agent` container, the test runner ignores it. Instead, it imports and runs the raw Python code directly in-memory to easily inspect step trajectories.
* **The Garden (Docker Containers):** The supporting database (**Qdrant**) and the search engine (**MCP Sidecar**) run inside isolated, containerized green-houses.
* **The Window (Port Mapping):** The host-based agent communicates with the containerized databases via local ports (`localhost:3000` for MCP and `localhost:6333` for Qdrant).

> ### 🛑 Critical Concept: Does the GitHub Actions VM connect to my local computer?
> **Absolutely not.** There is **no connection** between the GitHub Actions VM and your laptop. 
> * **Isolation:** The GitHub Actions runner is a brand-new, isolated virtual machine spinning up in a cloud data center. It has no access to your network, nor does it try to connect to your laptop.
> * **Self-Contained Pipeline:** When you push code, the GitHub runner VM downloads your repository, starts **its own clean, local Docker engine**, boots brand-new Qdrant and MCP containers *inside the VM*, runs the ingestion job *inside the VM*, and executes the tests against *its own local ports*.
> * **Ephemeral Life:** Once the workflow finishes, the GitHub VM and all its containers are permanently deleted. Your local laptop's databases and files remain completely untouched.

---

## 🐳 Section 4: Local Database Containerization

### 1. When is Docker Required?
* **Local Development & Manual Testing:** Docker Desktop must be running when you execute `make up`. Without it, the Qdrant database and MCP sidecar containers cannot boot locally.
* **Automated CI/CD:** When code is pushed, the GitHub VM uses Docker in the background. The GitHub Runner VM comes with Docker pre-installed, and our workflow commands it to boot the required services.

### 2. Why is Docker Required?
* **Cost Prevention:** Testing against live production cloud databases (like Qdrant Cloud) charges query fees and risks corrupting live user data. Containerizing Qdrant locally is free and completely isolated.
* **Schema Consistency:** Docker ensures that every developer and test environment uses the exact same database and sidecar versions, avoiding "works on my machine" bugs.

### 3. When is Docker NOT Required?
* **Host Testing:** The test execution engine (`pytest`, `make eval`, `make gate`) does not run inside a container. It runs directly on the host VM, allowing fast execution while querying the containerized databases.

### 4. How is the Vector Database populated? (The Ingestion Job)
* When the Qdrant container boots, it is **completely empty**. In order for the agent's tests to query Qdrant and retrieve answers, we must populate it.
* Inside our workspace, there is a folder called `ingestion/` that contains a one-shot database loader.
* When Docker Compose runs, it boots a temporary `ingestion` container that reads the source documents, embeds them, and uploads them to the local Qdrant container.
* In `docker-compose.yml`, the MCP sidecar has a dependency rule: `depends_on: ingestion: condition: service_completed_successfully`. This ensures the MCP sidecar does not start until the ingestion script has finished loading the documents, guaranteeing that our database is fully ready for testing!

---

## 📈 Section 5: The Regression Gate


### 1. What is an Evaluation Baseline?
A **baseline** is a committed benchmark file representing the minimum acceptable scores your agent must achieve to pass quality checks. It serves as a **quality floor**.
* **Score is $\ge$ Baseline:** The test passes. The agent is behaving correctly.
* **Score is $<$ Baseline:** The test fails. A regression occurred (e.g., routing failed, or formatting broke). The pipeline halts and blocks deployment.

### 2. The Evaluation Test Suites & Involved Files
To understand what quality tests are executed in CI/CD, we inspect the file architecture inside the `eval/` directory and how they map to our code tests:

#### 📂 Repository File Roles
*   `eval/test_fast.py` *(The Deterministic Suite)*: Defines quick, lightweight tests that verify agent logic without using paid LLM judge calls.
*   `eval/test_judge.py` *(The Judge Suite)*: Defines tests that use an independent LLM judge (Gemini) to evaluate answer quality and faithfulness.
*   `eval/compare_to_baseline.py` *(The Regression Gate)*: The script executed by the Makefile (`make gate`). It parses `baseline.json`, triggers the tests, and exits with code `1` on any drop.
*   `eval/baseline.json` *(The Score Floor)*: The JSON configuration that defines the required score for each test dataset.
*   `eval/trajectory_metrics.py` *(Custom Scoring Logic)*: Contains our custom metric code (`delegated_and_retrieved`, `routed_to_web_search`) that checks if specific tools were called.
*   `eval/fixtures/` & `eval/fixtures_web/` *(Test Input Data)*: JSON files containing the test questions and expected tool trajectories.

---

#### 🧪 What Tests Are Carried Out?

Our gating process runs two distinct types of evaluations:

##### A. Deterministic Routing Tests (`test_fast.py`)
These tests check the **process** (did the supervisor route the query correctly?) rather than the answer's wording. Since they only check tool name trajectories, they are **100% free and run in seconds**:
1.  **Knowledge Base Routing Test:** Sends a query about the ingested PDF reports (e.g., US-China AI gap). It asserts that the supervisor delegates to `kb_agent` and that `kb_agent` successfully calls the `search_article` tool.
2.  **Web Search Routing Test:** Sends a query about recent events (e.g., latest news). It asserts that the supervisor delegates to `web_search_agent` and that it calls `exa_search`.

##### B. LLM-as-a-Judge Quality Tests (`test_judge.py`)
These tests run when you invoke `make eval-judge`. They use an independent **Gemini** instance to grade the semantic content of the agent's answers:
1.  **Semantic Similarity (`final_response_match_v2`):** Gemini grades (from `0.0` to `1.0`) how well the agent's answer matches the meaning of the reference answer, ignoring cosmetic word differences.
2.  **Groundedness (`hallucinations_v1` - Optional):** Gemini compares the agent's output against the text blocks retrieved from Qdrant, verifying that the agent did not invent facts (hallucinate).

---

### 3. Understanding `baseline.json`
The baseline metrics are stored inside [`eval/baseline.json`](../eval/baseline.json):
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
Here, the gate requires a perfect `1.0` (100% success rate) on routing trajectories (asserting that the supervisor successfully routes to the correct specialist agents).

### 4. Ratcheting the Baseline
When you improve your agent's reasoning or add new features that raise quality:
1.  Run the test suite and confirm the higher scores.
2.  Manually increase the values in [`eval/baseline.json`](../eval/baseline.json) to match the new scores.
3.  Commit and push the file. This process of locking in a new quality floor is called **ratcheting**.

---
---

# Part II: Step-by-Step Implementation (Setup & Deployment)

Now let's configure Git, sync the workspace with GitHub, and set up our automated pipeline.

### 🗺️ Setup & Deployment Workflow Overview
To successfully publish your project and run your first automated evaluations, you will follow these sequential steps:

```mermaid
graph LR
    Step1["1. Setup Local Git & Commit<br>(Initialize Git, copy files & commit locally)"] --> Step2["2. Create Empty Repo on GitHub<br>(Create empty repository online)"]
    Step2 --> Step3["3. Store Secrets in GitHub Settings<br>(Add API keys & GCP credentials)"]
    Step3 --> Step4["4. Link, Push & Monitor Pipeline<br>(Link remote, push code & watch workflow run)"]

    %% Node Styling
    style Step1 fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style Step2 fill:#f8f9fa,stroke:#6c757d,stroke-width:2px,color:#333
    style Step3 fill:#fef7e0,stroke:#fbbc05,stroke-width:2px,color:#b06000
    style Step4 fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
```

---

## 💻 Section 6: Local Git Workspace Setup


### Step 1: Install Git
* **Mac:** Run `git --version` in terminal. If missing, it will prompt installation (or run `brew install git`).
* **Windows:** Download and run the installer from [git-scm.com](https://git-scm.com/).

### Step 2: Configure Your Git Identity
Configure Git with your developer name and email:
```bash
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"
```

---

## 📦 Section 7: Remote Repository Synchronization


### Option A: Command Line Interface (CLI)
1. Copy your project folder to a clean directory on your machine (e.g., `/Documents/my-rag-agent/`).
2. Open terminal in the new folder and initialize Git:
   ```bash
   git init
   ```
3. Stage and commit all files:
   ```bash
   git add .
   git commit -m "Initial commit: Import multi-agent RAG project"
   ```
4. Create a new repository on [GitHub.com](https://github.com/) (leave README/gitignore options **unchecked**).
5. Link and push your code:
   ```bash
   git remote add origin https://github.com/YOUR_USERNAME/my-rag-agent.git
   git branch -M main
   git push -u origin main
   ```

### Option B: Graphical User Interface (GitHub Desktop)
1. Copy your project folder to a clean directory.
2. In GitHub Desktop, select **File** -> **Add Local Repository...** and select your folder.
3. Click the **create a repository** link in the warning message.
4. Click **Commit to main**.
5. Click **Publish repository** to create the repository online and push files.

---

## 📋 Section 8: Gated Pipeline Automation


### Step 1: The `evals.yml` Workflow Architecture
The pipeline configuration must be saved in the root directory under `.github/workflows/evals.yml`. 

* **The complete workflow file can be found here:** [`../.github/workflows/evals.yml`](../.github/workflows/evals.yml)

#### 🔍 How the Workflow File Orchestrates CI/CD

```mermaid
graph LR
    subgraph Job1["Job 1: run-evals (CI)"]
        Checkout1[Checkout Code] --> InstallUV[Install uv & Python]
        InstallUV --> DockerCompose[Spin up local Qdrant/MCP]
        DockerCompose --> Pytest[Run pytest / make eval / make gate]
    end
    
    subgraph Job2["Job 2: deploy-production (CD)"]
        Auth[Authenticate with GCP] --> Build[Build & Push Agent image]
        Build --> Render[Generate service.yaml]
        Render --> DeployCloudRun[Deploy to Cloud Run]
    end
    
    Job1 -->|Success: Scores >= Baseline| Job2

    %% Subgraph and Node Styling
    style Job1 fill:#f8f9fa,stroke:#6c757d,stroke-width:2px,color:#333
    style Job2 fill:#f8f9fa,stroke:#6c757d,stroke-width:2px,color:#333
    style Checkout1 fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style InstallUV fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style DockerCompose fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style Pytest fill:#e8f0fe,stroke:#1a73e8,stroke-width:2px,color:#1a73e8
    style Auth fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style Build fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style Render fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
    style DeployCloudRun fill:#e6f4ea,stroke:#137333,stroke-width:2px,color:#137333
```

Here is a breakdown of the parts inside the file:

##### 1. Trigger Conditions (`on:`)
```yaml
on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]
```
* **Why:** This tells GitHub to run the pipeline automatically *every time* you push new code to the `main` branch or open a Pull Request.

##### 2. The Testing Job (`run-evals:`)
This job runs inside a clean, virtual Linux machine (`runs-on: ubuntu-latest`). 
* **Environment Variables (`env:`):** It loads your Cohere, Exa, and Gemini API keys securely from GitHub Secrets so the agent can make model and search calls during evaluation.
* **Step-by-Step Actions:**
  1. **`actions/checkout`**: Downloads your code onto the virtual machine.
  2. **`setup-uv`**: Installs `uv`, which is the lightning-fast Python package manager used to build virtual environments.
  3. **`docker compose up --build -d mcp qdrant --wait`**: Runs Docker Compose in the background to start local Qdrant and MCP sidecar containers. Because the `mcp` sidecar container depends on the `ingestion` service in `docker-compose.yml`, Docker Compose automatically runs the **Ingestion container** first, populating the Qdrant DB with the required test documents. The `--wait` flag tells GitHub Actions to pause the pipeline until this ingestion has successfully completed and the database is healthy!
  4. **`make eval` & `make gate`**: Installs test dependencies, runs the `pytest` assertions on routing behavior, and executes `compare_to_baseline.py` to compare results against your baseline scores.
  5. **`docker compose down`**: Cleans up all Docker containers so no resources are left leaking.

##### 3. The Deployment Job (`deploy-production:`)
```yaml
deploy-production:
  needs: run-evals
```
* **Why `needs: run-evals`?** This creates the **quality gate**. If a single test fails in the first job, the second job is skipped completely, protecting your live production site.
* **Step-by-Step Actions:**
  1. **`google-github-actions/auth`**: Signs into your Google Cloud account using the JSON key from `GCP_SA_KEY`.
  2. **`gcloud builds submit`**: Triggers Google Cloud Build to package your agent code and push the compiled Docker container to **Artifact Registry**. (The MCP container doesn't change, so we don't rebuild it).
  3. **`make configure-service`**: Generates the final production `service.yaml` deployment manifest by inserting your specific secrets (like database usernames and project IDs) into the template.
  4. **`gcloud run services replace`**: Deploys the service manifest to Google Cloud Run, instantly rolling out the new revision.

> [!NOTE]
> **Directory Setup Check:**
> If you keep your project nested in a subfolder (like `my-subfolder/`), you must open `.github/workflows/evals.yml` and uncomment the `defaults` configuration so the runner runs the tests in the correct directory:
> ```yaml
> defaults:
>   run:
>     working-directory: my-subfolder
> ```

### Step 2: Securing Secrets in GitHub Settings
To prevent leakages, API keys and GCP service account keys are stored securely inside GitHub Settings:

> #### 🔑 Repository Secrets vs. Environment Secrets
> When configuring your credentials, GitHub offers different levels of access control:
> * **Repository Secrets:** Shared globally across all branches and workflows in this repository. These are simple to configure and work well for general developer workflows.
> * **Environment Secrets:** Tied to a specific deployment environment (like `production` or `staging`). Workflows must explicitly declare the target environment to use these secrets, allowing you to enforce strict guardrails (like requiring administrator approval before a workflow can access production keys).
> 
> *In this guide, we are setting up **Repository Secrets** to keep the initial configuration simple.*

1. In your GitHub repository page, click **Settings** -> **Secrets and variables** -> **Actions**.
2. Click **New repository secret**.
3. Create the following secrets required for evaluations:
   * `COHERE_API_KEY`: *(your cohere trial or production key)*
   * `EXAAI_API_KEY`: *(your Exa search key)*
   * `GOOGLE_API_KEY`: *(your Gemini key from AI Studio)*
4. Create the following secrets required for GCP deployment:
   * `GCP_PROJECT_ID`: *(your GCP Project ID)*
   * `GCP_REGION`: *(your deployment region, e.g. us-central1)*
   * `GCP_CLOUDSQL_INSTANCE`: *(your connection name, e.g., project:region:db-instance)*
   * `GCP_DB_USER`: *(your Database user)*
   * `GCP_QDRANT_COLLECTION`: *(your vector collection name)*
   * `GCP_SA_KEY`: *(the JSON key string of your GCP Service Account)*

#### 🔑 How to Get Your GCP Service Account JSON Key (`GCP_SA_KEY`)

To allow GitHub Actions to build Docker containers and deploy to Google Cloud Run, you need a Service Account with the following permissions:
- **Cloud Build Editor** (`roles/cloudbuild.builds.editor`): To trigger Docker image builds.
- **Cloud Run Admin** (`roles/run.admin`): To deploy services and configure public endpoints.
- **Storage Admin** (`roles/storage.admin`): To upload the code/source context to Google Cloud Storage for Cloud Build.
- **Service Account User** (`roles/iam.serviceAccountUser`): To assign the runtime service account (`agent-assistant-identity`) to the Cloud Run service.

Run the following commands in your local terminal to create this CI/CD deployer service account, grant it the required roles, and retrieve its JSON credentials file (make sure your `.env` is sourced so `$PROJECT_ID` is populated):

1. **Create the deployer service account:**
   ```bash
   gcloud iam service-accounts create github-actions-deployer \
       --display-name="GitHub Actions CI/CD Deployer"
   ```

2. **Grant the required project-level roles:**
   ```bash
   # Cloud Build Editor
   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
       --member="serviceAccount:github-actions-deployer@$PROJECT_ID.iam.gserviceaccount.com" \
       --role="roles/cloudbuild.builds.editor"

   # Cloud Run Admin
   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
       --member="serviceAccount:github-actions-deployer@$PROJECT_ID.iam.gserviceaccount.com" \
       --role="roles/run.admin"

   # Storage Admin
   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
       --member="serviceAccount:github-actions-deployer@$PROJECT_ID.iam.gserviceaccount.com" \
       --role="roles/storage.admin"

   # Service Account User
   gcloud projects add-iam-policy-binding "$PROJECT_ID" \
       --member="serviceAccount:github-actions-deployer@$PROJECT_ID.iam.gserviceaccount.com" \
       --role="roles/iam.serviceAccountUser"
   ```

3. **Mint the JSON key credentials file:**
   ```bash
   gcloud iam service-accounts keys create ./gcp-sa-key.json \
       --iam-account="github-actions-deployer@$PROJECT_ID.iam.gserviceaccount.com"
   ```

4. **Copy the key:** Open the generated `./gcp-sa-key.json` file, copy the entire contents, and paste them into the value field for the `GCP_SA_KEY` secret on GitHub.

5. **Clean up:** Delete the local key file immediately for security:
   ```bash
   rm ./gcp-sa-key.json
   ```

> **Keep your keys secure!**
> Never commit `gcp-sa-key.json` to Git or share it publicly. Always delete the local file immediately after copying its contents into GitHub Secrets.

### Step 3: Pushing & Pipeline Execution Monitoring
Commit your workflow and push the changes:
```bash
git add .
git commit -m "Configure Gated CI/CD pipeline"
git push origin main
```
Go to the **Actions** tab in your GitHub repository. You will see a workflow start running. Click on it to inspect build, test, and deployment steps in real time.
