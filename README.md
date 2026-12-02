# MarketLens AI

**Market Intelligence & Analytics Copilot**
*Research. Analyze. Visualize. Decide.*

MarketLens AI is an interactive AI-powered analytics and research application. It brings together dataset analysis, evidence-backed market research, sentiment inference and prompt-generated interactive dashboards in one workspace. Users can also provide a reference image to guide a dashboard's visual design without changing the underlying data or calculations.

> **Project scope:** MarketLens AI is a portfolio/demo application intended to be run in a controlled local or single-instance environment. It is not a hosted, production-hardened multi-tenant SaaS service. Do not expose it directly to the public internet or use confidential client data in a public demonstration.

---

## Contents

- [What you can do](#what-you-can-do)
- [How it works](#how-it-works)
- [Technology stack](#technology-stack)
- [Requirements](#requirements)
- [Get the project](#get-the-project)
- [Install uv and Python](#install-uv-and-python)
- [Configure the environment](#configure-the-environment)
- [Start PostgreSQL and Redis](#start-postgresql-and-redis)
- [Install backend dependencies](#install-backend-dependencies)
- [Start the API and research worker](#start-the-api-and-research-worker)
- [Start the frontend](#start-the-frontend)
- [Configure an LLM provider](#configure-an-llm-provider)
- [Try the demo](#try-the-demo)
- [Run tests and quality checks](#run-tests-and-quality-checks)
- [Project structure](#project-structure)
- [Additional documentation](#additional-documentation)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Security and local data](#security-and-local-data)

## What you can do

- **Conversational analytics workspace:** Upload CSV/XLSX files, ask business questions in natural language, attach reference images, choose an available model and follow asynchronous job progress.
- **Agentic research workflow:** A LangGraph workflow coordinates Supervisor, Collector and Analyst stages.
- **Dataset-grounded analysis:** The system produces validated declarative analytics plans and executes calculations deterministically in Python rather than executing arbitrary model-generated code.
- **External evidence retrieval:** Retrieve FRED economic indicators and GNews articles when the corresponding credentials are configured.
- **Evidence and citations:** Inspect source references, source metadata, objective-level evidence assessments and citations in research results.
- **Sentiment inference:** Run inference using the bundled classical machine-learning sentiment model.
- **Interactive visualizations:** Explore Plotly charts with hover details, zoom, pan, legend controls and chart-point selection.
- **Prompt-generated dashboards:** Generate dashboard snapshots from natural-language requests, including KPI cards, filters and linked chart/table filtering. Save, reopen, refine, rename and delete dashboards.
- **Reference-image-guided styling:** Use an uploaded or pasted image as visual guidance for dashboard colors, typography, spacing and layout. Reference images guide presentation; they are not treated as data sources.
- **Multiple model providers:** Select Ollama, Groq or OpenAI. Groq and OpenAI credentials are managed by the signed-in user in Settings.
- **Security and evaluation controls:** Apply request, tool and dashboard guardrails, bounded conversation context, user-scoped Redis tool caching and offline evidence/citation evaluation.

## How it works

### System architecture

MarketLens AI is easiest to explain in three small diagrams. Each answers a different question:

1. **Product & system architecture** — how the React UI, FastAPI, PostgreSQL, Redis, research worker, file storage and external services connect.
2. **AI workflow** — how a request moves through source selection, evidence review and deterministic analytics before producing a research report or dashboard. Reference images influence dashboard styling only.
3. **Deployment & runtime** — how the frontend, `scripts/serve.py`, API and worker run locally, and how Docker Compose supplies PostgreSQL and Redis.

### 1. Product & system architecture

This overview shows how the React workspace, FastAPI backend, asynchronous research worker, supporting infrastructure and external services fit together.

![MarketLens AI product and system architecture](docs/architecture/system-architecture.svg)

### 2. AI research & dashboard workflow

This diagram follows a request through orchestration, evidence collection and review, deterministic dataset analysis, and report or dashboard generation. Reference images provide visual-design guidance only; they do not become analytical data sources.

![MarketLens AI AI research and dashboard workflow](docs/architecture/ai-research-workflow.svg)

### 3. Deployment & runtime

This view explains how the frontend, `scripts/serve.py`, FastAPI and the research worker run, and how Docker Compose provides PostgreSQL and Redis for a local demonstration.

![MarketLens AI deployment and runtime architecture](docs/architecture/deployment-runtime.svg)

The editable [three-page diagrams.net source](docs/architecture/marketlens-architecture.drawio), [architecture guide](docs/architecture/README.md), and PNG/SVG/Graphviz exports are included in `docs/architecture/`.

## Technology stack

| Area | Technology |
|---|---|
| Backend API | Python 3.13, FastAPI, Pydantic, asyncpg |
| Agent orchestration | LangChain, LangGraph |
| Tool integration | FastMCP; internal analytics, external research and sentiment tools |
| Persistence and job queue | PostgreSQL, Redis Streams, transactional outbox |
| Model providers | Ollama, Groq, OpenAI |
| Analytics | Pandas, NumPy, validated deterministic execution |
| Frontend | React, TypeScript, Vite, Bootstrap/CSS |
| Visualizations | Plotly, react-plotly.js |
| Tests and quality | Pytest, pytest-asyncio, Ruff, Oxlint, TypeScript/Vite build |

## Requirements

Install or have access to the following:

| Requirement | Version / notes |
|---|---|
| Git | Current version; required to clone and update the repository |
| Python | 3.13; `uv` can install and manage it for the project |
| uv | Python project/dependency manager |
| Node.js | 22 or later, with npm |
| Docker | Docker Engine / Docker Desktop with Compose, or existing PostgreSQL and Redis services |
| PostgreSQL | Required for users, jobs, settings and saved dashboards |
| Redis | Required for the asynchronous research queue and scoped tool cache |
| LLM provider | At least one: Ollama, Groq or OpenAI |

Optional: FRED and GNews credentials enable the corresponding external evidence sources. A vision-capable model is needed for reference-image analysis.

## Get the project

Open a terminal (Ubuntu/WSL, macOS or Linux) or PowerShell on Windows.

```bash
git clone https://github.com/AnupamKNN/Async_Market_Intelligence_Research_Agent.git
cd Async_Market_Intelligence_Research_Agent
```

To update an existing checkout later, run this from the repository directory:

```bash
git pull --ff-only
```

If the repository is private, configure GitHub access before cloning. If the release is published from a non-default branch, select that branch when cloning or switch to it after cloning.

## Install uv and Python

`uv` is used to create the project environment, install Python dependencies and run project commands. The official installation options are documented at [Astral's uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

### Ubuntu / WSL / macOS / Linux

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart the terminal or reload your shell configuration if `uv` is not immediately found. Verify the installation:

```bash
uv --version
```

### Windows PowerShell

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new PowerShell window and verify:

```powershell
uv --version
```

### Install Python 3.13 using uv

From the repository root:

```bash
uv python install 3.13
uv python pin 3.13
python --version
```

The project commands below use `uv run`, so you do not need to create or activate a virtual environment manually.

## Configure the environment

From the repository root, create your local environment file:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure at least:

- PostgreSQL connection settings and password.
- Redis connection settings if you are not using the Compose defaults.
- Default model provider and model, if you do not plan to select one in the UI.
- Any optional FRED or GNews credentials you intend to use.

Do not commit `.env` or paste API keys into source files. The example configuration is designed for a local Ollama demonstration using `qwen3.5:9b`. You can use another compatible model/provider by changing the environment configuration or selecting it in the application.

## Start PostgreSQL and Redis

The repository includes a Docker Compose configuration for PostgreSQL and Redis. Start both services from the repository root:

```bash
docker compose up -d postgres redis
docker compose ps
```

The example Compose configuration maps PostgreSQL to host port `5433` and Redis to `6379`. The application must use the same PostgreSQL host port configured in `.env`.

If a port is already occupied, change the host port mapping and the matching application connection setting before starting the services. Do not start a second PostgreSQL instance on an occupied port.

If you already have a configured PostgreSQL instance and database, you can use it instead and start only Redis:

```bash
docker compose up -d redis
```

To stop the Compose services when finished:

```bash
docker compose down
```

This command keeps named volumes. Do not add `-v` unless you intentionally want to remove the local database volume and its data.

## Install backend dependencies

From the repository root:

```bash
uv sync --locked
```

This installs the dependencies recorded in `uv.lock` and creates the project environment. The normal setup includes the runtime, analytics/ML inference and development/test dependencies. Large optional notebook and deep-learning training dependencies are not part of the standard installation.

Optional research notebook dependencies:

```bash
uv sync --locked --group research-notebooks
```

Optional deep-learning training dependencies (large install; hardware/CUDA compatibility may need additional consideration):

```bash
uv sync --locked --group deep-learning
```

## Start the API and research worker

For the combined single-terminal runtime, run this from the **repository root**:

```bash
uv run python scripts/serve.py
```

The runtime supervisor starts the FastAPI/Uvicorn API, waits for API readiness, and then starts the asynchronous research worker. API and worker logs are displayed in the same terminal. Press `Ctrl+C` to request a coordinated shutdown.

- **Application API:** http://127.0.0.1:8000
- **OpenAPI / Swagger documentation:** http://127.0.0.1:8000/docs

For local development with the development launcher, use:

```bash
uv run scripts/dev.py
```

Use the combined `scripts/serve.py` runtime when you want the API and worker managed together in one terminal. Do not start a second worker manually while the supervisor is already running.

## Start the frontend

Open a **second terminal**. From the repository root:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

On Windows PowerShell, use `Copy-Item .env.example .env.local` instead of `cp`.

Open the frontend at http://127.0.0.1:5173.

The frontend reads `VITE_API_BASE_URL` from `frontend/.env.local`. The example value points to the local API at `http://127.0.0.1:8000/api/v1`. Keep `.env.local` out of version control.

## Configure an LLM provider

MarketLens AI supports Ollama, Groq and OpenAI.

### Option A: Ollama (local model)

1. Install Ollama from [ollama.com](https://ollama.com/) and make sure its service is running.
2. Pull the example model:

   ```bash
   ollama pull qwen3.5:9b
   ollama list
   ```
3. Confirm the provider/model defaults in `.env`, or select Ollama and an available model from the Workspace model selector.

For reference-image analysis, select a model that supports vision. Model capabilities vary; a text-only model cannot perform image understanding.

### Option B: Groq or OpenAI

1. Create an API key with the provider.
2. Register and log in to MarketLens AI.
3. Open Settings and enter your own provider API key and preferred chat model.
4. Select that provider/model in the Workspace when submitting a research request.

Provider credentials are user-managed in Settings. Never commit personal provider keys to `.env.example`, source code or the repository. Provider availability, limits and pricing depend on the provider account and plan.

### Optional external research sources

FRED economic indicators and GNews article retrieval require their respective credentials. If credentials are not configured, the application can still demonstrate uploaded-dataset analysis and other enabled workflows; the report should indicate the resulting external-evidence limitations.

## Try the demo

A synthetic retail dataset is included:

```text
examples/retail_sales_demo.csv
```

It is intended for demonstrating upload and natural-language analytics; it is not real customer or market data.

Suggested natural-language examples are available in [`examples/demo_prompts.md`](examples/demo_prompts.md). A recommended walkthrough is:

1. Register a user and log in.
2. Upload `examples/retail_sales_demo.csv` in the Workspace.
3. Ask for sales, product, region or time-period analysis.
4. Request an interactive dashboard and inspect its KPIs, charts, filters and cross-filtering.
5. Attach or paste a reference image and generate/refine a dashboard design. Confirm that the reference changes only visual presentation, not the dataset or calculations.
6. Run a research request with relevant external sources configured and inspect the report evidence/citations.
7. Save the dashboard, open Saved Dashboards, rename it and reopen it.

For a fuller presentation sequence, see [`docs/DEMO_RUNBOOK.md`](docs/DEMO_RUNBOOK.md).

## Run tests and quality checks

Run backend checks from the repository root:

```bash
uv run pytest -q
uv run ruff check src tests scripts
```

Run frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

The test suite covers schema validation, analytics planning/execution, evidence normalization, orchestration, worker/job handling, authentication, dataset ingestion, reference-image handling, visualization generation, provider access, guardrails and saved-dashboard construction.

## Project structure

```text
src/market_intelligence/
  api/                  FastAPI app and versioned API endpoints
  orchestration/        Supervisor, Collector, Analyst, graph and visualizations
  workers/              Redis Streams research worker
  mcp/                  Internal analytics, external research and sentiment tools
  services/             Application services, model integrations and guardrails
    agent_guardrails.py             Request/tool/output validation guardrails
    conversation_memory.py          Bounded conversation context and memory
    dashboard_builder.py            Dashboard snapshot and visualization assembly
    dashboard_design_spec.py        Dashboard visual-design specification
    dataset_analytics_context.py    Dataset context for analytical workflows
    dataset_grounded_report.py      Dataset-grounded report and provenance support
    llm_gateway.py                  LLM provider gateway and request handling
    provider_access.py              Provider/model access resolution
    reference_image_analyzer.py     Reference-image design analysis
    research_report.py              Research report assembly
    structured_output.py            Structured model-output handling
    user_model_context.py            User-specific model context/settings
    user_secrets.py                 User credential storage and access
  db/repositories/      PostgreSQL persistence
  schemas/              Request, response and structured-output schemas
frontend/
  src/pages/            Landing, login, workspace, datasets and dashboards
  src/components/       Charts, reports and UI components
  src/services/         Typed API clients
examples/               Synthetic demo dataset and suggested prompts
docs/                   AI capabilities, security, gateway, evaluation, demo and architecture guides
scripts/                Development, combined runtime and evaluation launchers
tests/                  Unit, integration and security regression tests
infrastructure/         PostgreSQL initialization and supporting configuration
```

## Additional documentation

- [AI capabilities and implementation scope](docs/AI_CAPABILITIES.md)
- [AI security and guardrails](docs/AI_SECURITY.md)
- [LLM gateway, Portkey and LangSmith](docs/LLM_GATEWAY.md)
- [Evaluation guide](docs/EVALUATION_GUIDE.md)
- [Demo runbook](docs/DEMO_RUNBOOK.md)
- [Implementation notes](docs/IMPLEMENTATION_NOTES.md)
- [Final acceptance checklist](docs/FINAL_ACCEPTANCE_CHECKLIST.md)
- [Single-command API and worker runtime](docs/SINGLE_COMMAND_RUNTIME.md)
- [Architecture diagrams and implementation notes](docs/architecture/README.md)

## Troubleshooting

### `uv: command not found`

Open a new terminal after installing uv. If it is still unavailable, follow the PATH instructions printed by the installer or revisit the [official installation guide](https://docs.astral.sh/uv/getting-started/installation/).

### Python 3.13 is not available

Run:

```bash
uv python install 3.13
uv python pin 3.13
uv sync --locked
```

### PostgreSQL connection fails

- Confirm `docker compose ps` shows PostgreSQL as running.
- Check the PostgreSQL host port in `.env` against the Compose mapping. The example host port is `5433`.
- Confirm the database name, username and password match the initialized database.
- If you use native PostgreSQL, ensure the configured database and role already exist.

### Redis connection or worker startup fails

- Confirm Redis is running with `docker compose ps`.
- Check the Redis URL/host/port in `.env`.
- Start the API and worker using `uv run python scripts/serve.py` from the repository root so both receive the same environment configuration.

### Frontend cannot reach the API

- Confirm the API is listening at `http://127.0.0.1:8000`.
- Check `frontend/.env.local` and its `VITE_API_BASE_URL` value.
- Restart the Vite development server after changing `.env.local`.

### Ollama model is unavailable

- Confirm the Ollama service is running.
- Run `ollama list` and verify that the selected model is installed.
- Pull the model if necessary, then refresh the model list in the application.

### External research returns limited evidence

FRED and GNews are optional integrations. Confirm that their credentials are configured and that the providers are reachable. Empty or unavailable external sources should be treated as evidence limitations, not as proof that the corresponding real-world event or indicator does not exist.

## Known limitations

- This repository demonstrates a local/single-instance application; production internet exposure requires additional infrastructure, operational hardening, monitoring, backups, and deployment-specific security review.
- Email/password authentication is the supported login path in this demo. Google OAuth is not enabled until a complete OAuth configuration is provided.
- The saved dashboard represents a snapshot of completed research/analytics output. A refined analysis creates a new result; save again to update the saved snapshot.
- Vision-guided dashboard design requires a vision-capable selected model.
- External-source coverage depends on configured credentials and provider availability.
- Provider features, context windows, response quality, limits and pricing vary by model and provider.

## Security and local data

- Never commit `.env`, `frontend/.env.local`, provider credentials, `data/.secrets/`, uploaded files, local databases or private user data.
- Uploaded datasets and reference images are stored in configured local storage directories; user metadata, jobs and saved dashboard records are persisted in PostgreSQL.
- The included retail dataset is synthetic. Use non-confidential data for demonstrations.
- Treat model outputs and external research as untrusted input; validate findings against the cited sources before making business decisions.

---

## License and usage

Review the repository's license and third-party dependency terms before redistributing or using this project commercially. If no license file is present, do not assume that the repository grants broad reuse rights.
