# Consolidated portfolio demo delivery

## Included in this build

- Complete FastAPI/React application source, tests, lockfiles, examples and infrastructure setup.
- LangGraph Supervisor/Collector/Analyst orchestration and FastMCP analytics, research and sentiment tools.
- Research and dashboard-specific asynchronous job paths, PostgreSQL persistence, Redis Streams and authenticated SSE.
- Per-user Groq/OpenAI key settings, provider gating, Ollama fallback and theme/profile pages.
- Conversational research report, interactive Markdown tables, Plotly visualizations and saved dashboard lifecycle.
- Reference-image-guided dashboard design and deterministic uploaded-dataset analytics.
- Configurable Ollama context window. The default is `OLLAMA_NUM_CTX=8192`; lower it if the local model/hardware needs a smaller context.
- The trained classical sentiment model required by the API runtime.
- Updated README, demo runbook, GenAI/Agentic AI capability map and final acceptance checklist.

## Deliberately excluded from the archive

- `.env`, `frontend/.env.local`, user uploads and reference-image uploads.
- `data/.secrets/user-settings.key` and all local database/data files.
- Python virtual environments, Node modules and generated build output.
- Optional LSTM training checkpoints and experiment databases; the running application loads the bundled classical sentiment model.

**Important:** Keep the existing `data/.secrets/user-settings.key` in your working project when overlaying this source. It is used to decrypt personal provider keys already stored in PostgreSQL. If it is lost, saved keys must be entered again.

## Validation performed in the packaging environment

- Python source compilation: passed.
- Focused, dependency-light tests (`research_report`, `crag`, `product_limits`): 40 passed.
- Ollama gateway context forwarding: verified with a stubbed provider adapter.
- `uv lock --check --offline`: passed.
- ZIP integrity: verified.

A full project `uv sync` could not complete because package-index DNS resolution failed. The complete backend suite, Ruff and frontend production build were therefore not rerun on this packaging copy. The latest source had previously been tested by the project owner, but this consolidated copy requires the final local acceptance commands in `docs/FINAL_ACCEPTANCE_CHECKLIST.md`.

## AI capability accuracy

See `docs/AI_CAPABILITIES.md`. This build implements tool-augmented structured-data research, LangGraph agents, MCP tool use, source selection, CRAG and semantic caching. It does not claim HyDE, embedding-based MMR/hybrid document retrieval, RAGAS/DeepEval, PyRIT or Logfire as implemented features.
