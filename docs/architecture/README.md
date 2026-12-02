# MarketLens AI Architecture

The architecture is split into three simple diagrams so each can be explained independently. The editable diagrams.net source is [`marketlens-architecture.drawio`](marketlens-architecture.drawio).

## 1. Product & system architecture

![Product and system architecture](system-architecture.svg)

This is the main overview: React + TypeScript is the user interface; FastAPI provides the authenticated application API; PostgreSQL stores authoritative application state; Redis Streams carries background jobs and progress events; and the research worker runs the LangGraph workflow and FastMCP tools. Uploaded datasets and reference images live in local file storage. Model and market-data calls go to configured providers.

## 2. AI workflow

![AI workflow](ai-research-workflow.svg)

The Supervisor plans the request and selects internal analytics, external research, or both. Evidence is reviewed before deterministic Python analytics. The workflow then produces either a cited research report or an interactive dashboard.

Two input types have deliberately different roles:

- **CSV/XLSX datasets** are analytical inputs. Their data and validated schema can drive the calculations and dashboard values.
- **Reference images** are presentation inputs. Vision analysis produces a dashboard design specification for palette, layout and typography; it does not supply data, KPI values or business semantics.

## 3. Deployment & runtime

![Deployment and runtime](deployment-runtime.svg)

The browser loads the React/Vite development server, which communicates with FastAPI over HTTP/SSE. `scripts/serve.py` supervises two separate Python child processes: the Uvicorn API and the research worker. `compose.yaml` supplies PostgreSQL and Redis; the frontend, API and worker are not defined as Compose containers. The worker starts FastMCP tool subprocesses during graph execution.

## Important implementation boundaries

- PostgreSQL is the authoritative store for application records, job state and results. Redis Streams carries queued work and progress/report events.
- The worker's outbox publisher moves committed jobs into Redis Streams; the worker consumes jobs using a consumer group and persists results in PostgreSQL.
- The MCP tool bridge starts internal analytics, external research and sentiment FastMCP subprocesses for graph execution.
- Internal retail analytics query the built-in PostgreSQL `analytics.retail_transactions` table. External research uses FRED and GNews when configured and selected.
- Supported model providers are Ollama, Groq and OpenAI. Groq/OpenAI can optionally route through Portkey. LangSmith tracing is optional and disabled by default.
- The bundled sentiment model is for customer-review polarity; it is not a financial-news sentiment model.
- CRAG in this project is a bounded evidence-quality and corrective-news retrieval step, not a general-purpose vector RAG system. The implementation does not include an adaptive-RAG router, HyDE retriever or MMR stage.

## Source files

Each diagram has an editable Graphviz `.dot` source and SVG/PNG exports. The combined `marketlens-architecture.drawio` contains three native, editable diagrams.net pages.
