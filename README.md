# Async Market Intelligence & Research Agent (ASYNC)

An interactive portfolio demonstration of an AI-powered market intelligence application. Users upload structured datasets, ask business questions in natural language, run asynchronous research workflows, inspect evidence-backed findings and visualizations, and save interactive dashboards.

> **Demo scope:** This repository is designed to demonstrate a complete AI analytics product in a local development environment. It is not a hosted multi-tenant SaaS deployment.

## What the application demonstrates

- **Conversational research workspace** with persistent conversations, job progress streaming, dataset attachment, model selection and reference-image upload/paste.
- **LangGraph research workflow** using Supervisor, Collector and Analyst stages.
- **Internal analytics** over uploaded CSV/XLSX datasets, with validated declarative plans and deterministic Python execution.
- **External research** using FRED economic indicators and GNews articles when API credentials are configured.
- **Evidence provenance** with source IDs, source metadata, objective-level assessments and citations.
- **Sentiment inference** using the bundled trained classical ML model.
- **Interactive Plotly visualizations** with hover details, zoom, pan, legend controls and chart-point selection.
- **Prompt-generated dashboard snapshots** built from research and dataset analytics, with KPI cards, filters, linked chart/table filtering, rename, save, reopen and delete.
- **Reference-image-guided dashboard styling**. Reference images guide visual design; they are not treated as datasets.
- **Provider selection** for Ollama, Groq and OpenAI. Jobs retain the provider/model selected when the request is submitted; otherwise configured defaults apply. Groq/OpenAI keys are managed by each signed-in user in Settings.
- **Agent security and evaluation** with request/tool/dashboard guardrails, bounded conversation context, tenant-scoped Redis tool caching, and offline evidence/citation evaluation.
- **Optional AI observability and gateway routing** through LangSmith and a self-hosted Portkey gateway.
- **Email/password authentication** is the supported login path in this demo. Google sign-in has been removed until a complete OAuth flow is configured.

## Main user journey

1. Register or log in.
2. Open the Workspace and attach a CSV/XLSX dataset.
3. Optionally paste or attach reference images to guide the dashboard's visual style.
4. Select an available LLM provider/model and describe the analysis in natural language.
5. Follow asynchronous progress while the Supervisor plans the work, the Collector assesses evidence and the Analyst interprets validated results.
6. Review the report, evidence, dataset analytics and interactive charts.
7. Select **Save dashboard** to create a persistent dashboard snapshot.
8. Open **Saved dashboards** to filter, cross-filter, rename, refine in the Workspace or delete dashboards.

## Architecture

```mermaid
flowchart TD
    UI[React Workspace] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    API --> OUTBOX[Transactional Outbox]
    OUTBOX --> REDIS[(Redis Streams)]
    REDIS --> WORKER[Async Research Worker]
    WORKER --> GRAPH[LangGraph Workflow]
    GRAPH --> SUP[Supervisor]
    SUP --> RET[Internal / External Retrieval]
    RET --> COL[Collector]
    COL --> AN[Analyst]
    AN --> MET[Deterministic Metrics & Plotly Specs]
    MET --> DB
    UI --> DASH[Saved Dashboard API]
    DASH --> DB
```

### Technology

| Area | Stack |
|---|---|
| Backend | Python 3.13, FastAPI, Pydantic, asyncpg |
| Agent orchestration | LangChain, LangGraph |
| Tools | FastMCP internal analytics, external research and sentiment tools |
| Persistence / queue | PostgreSQL, Redis Streams, transactional outbox |
| Models | Ollama, Groq, OpenAI (provider selectable) |
| Analytics | Pandas, NumPy, deterministic validated execution |
| Frontend | React, TypeScript, Vite, Bootstrap/CSS |
| Visualization | Plotly / react-plotly.js |
| Tests | Pytest, pytest-asyncio, Ruff, frontend lint/build |

## Requirements

- Python 3.13
- `uv`
- Node.js 22 or later and npm
- Docker Engine / Docker Desktop with WSL integration, or an existing PostgreSQL and Redis service
- At least one model provider: a locally running Ollama model, or a configured Groq/OpenAI API key
- Optional: FRED and GNews API keys for external evidence retrieval

## AI engineering documentation

- [Implemented AI capabilities and intentionally deferred techniques](docs/AI_CAPABILITIES.md)
- [LLM gateway, Portkey and LangSmith configuration](docs/LLM_GATEWAY.md)
- [Agent security and guardrail layers](docs/AI_SECURITY.md)
- [Offline evaluation and security regression testing](docs/EVALUATION_GUIDE.md)

## Quick start

### 1. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set the PostgreSQL password. Add credentials for the model and external research providers you intend to use. Never commit `.env`.

The example configuration uses local Ollama with `qwen3.5:9b` so the default demonstration does not depend on a cloud API quota. Ensure Ollama is running and that the configured model is installed (`ollama pull qwen3.5:9b`). You can instead select Groq or OpenAI in the Workspace after configuring the corresponding API key and model ID. For reference-image analysis, choose a model that advertises vision capability in the model catalogue.

### 2. Start PostgreSQL and Redis

The included Compose file runs PostgreSQL and Redis:

```bash
docker compose up -d postgres redis
docker compose ps
```

The default PostgreSQL host port is `5433`, and Redis uses `6379`. If a port is already occupied, choose another available host port in `.env` before starting Compose. The same PostgreSQL port is used by the application.

If you already have a native PostgreSQL instance with the `market_intelligence` database and configured role, you can use it instead of the Compose PostgreSQL service. In that case, start only Redis:

```bash
docker compose up -d redis
```

Do not start a second PostgreSQL instance on an occupied host port.

### 3. Install Python dependencies

```bash
uv sync
```

The default sync installs runtime, data/analytics, ML-inference and development-test dependencies. Large optional notebook and CUDA/PyTorch groups are intentionally excluded from the normal demo setup.

Optional research notebook dependencies:

```bash
uv sync --group research-notebooks
```

Optional deep-learning training dependencies (large CUDA/PyTorch install):

```bash
uv sync --group deep-learning
```

### 4. Start the backend and worker

From the repository root:

```bash
uv run scripts/dev.py
```

This loads `.env`, starts FastAPI, waits for the API to accept connections, and then starts the asynchronous research worker. Use this development script so the API and worker receive the same environment configuration.

- API: http://127.0.0.1:8000
- OpenAPI docs: http://127.0.0.1:8000/docs

### 5. Start the React frontend

In a second terminal:

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Open http://127.0.0.1:5173.

The frontend uses `VITE_API_BASE_URL` from `frontend/.env.local`. Keep that local file out of version control.

## Demo dataset and prompts

A small synthetic retail sales file is included at `examples/retail_sales_demo.csv`. It is for demonstrating CSV upload and natural-language analytics; it is not real customer or market data.

Suggested demo prompts are in `examples/demo_prompts.md`.

## Model-provider behavior

- A provider/model explicitly selected in the Workspace is saved with the research job and applied consistently to the Supervisor, Collector and reference-image analysis settings.
- If the job has no explicit selection, the `.env` defaults are used.
- Ollama is useful for local, repeatable demonstrations without consuming cloud API quotas. Install a model and ensure the Ollama service is running before selecting it.
- Groq/OpenAI availability, request limits and pricing depend on the account and service tier. A provider failure does not invalidate completed retrieval/analytics work: the Analyst emits a clearly labelled low-confidence Collector-based fallback rather than fabricating a model interpretation.
- FRED/GNews are optional. When their credentials are missing or a provider returns no records, the report should show the corresponding evidence limitations.

## Testing and quality checks

```bash
uv run pytest -q
uv run ruff check src tests
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

Tests cover schema validation, data analytics planning/execution, evidence normalization, orchestration, worker/job handling, auth, dataset ingestion, reference-image handling, visualization generation and saved-dashboard snapshot construction.

## Project layout

```text
src/market_intelligence/
  api/                  FastAPI app and versioned endpoints
  orchestration/        Supervisor, Collector, Analyst, graph and visualizations
  workers/              Redis stream research worker
  mcp/                  Internal analytics, external research and sentiment tools
  services/             Analytics, evidence, auth, dashboards and model services
  db/repositories/      PostgreSQL persistence
  schemas/              Request, response and structured-output schemas
frontend/
  src/pages/            Landing, login, workspace, datasets and dashboards
  src/components/       Charts, dataset analytics and UI components
  src/services/         Typed API clients
examples/               Synthetic demo dataset and sample prompts
artifacts/sentiment/    Bundled sentiment inference artifacts
scripts/                Development startup and smoke-test scripts
tests/                  Unit and integration tests
infrastructure/         PostgreSQL initialization scripts
```

## Data, credentials and privacy

- `.env`, `frontend/.env.local`, uploaded datasets and reference-image uploads are local files and must not be committed.
- The application stores uploaded datasets and reference images under the configured local storage directories, and stores user-specific metadata and research jobs in PostgreSQL.
- The provided example dataset is synthetic. Bring your own CSV/XLSX for other demonstrations.
- Do not upload confidential client data into a public portfolio demo.

## Known demo limitations

- The application is intended for local demonstrations and portfolio walkthroughs, not production internet exposure.
- The dashboard is a persisted snapshot of completed research/analytics output. Re-running a refined analysis creates a new research result; the original saved dashboard remains unchanged unless saved again from that result.
- Provider capabilities vary by model. Vision-guided design analysis requires a vision-capable selected model.
- Optional external sources require their own API credentials and may return incomplete coverage.
