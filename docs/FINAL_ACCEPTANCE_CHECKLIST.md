# Final demo acceptance checklist

Run the automated checks from the project root:

```bash
uv sync --locked
uv run pytest -q
uv run ruff check src tests
cd frontend
npm ci
npm run lint
npm run build
```

Then verify the following in a fresh demo account:

- [ ] Login, logout, profile editing and account menu work.
- [ ] Light, dark and system themes apply consistently, including Saved Dashboards.
- [ ] Dataset upload supports CSV/XLSX and dataset metadata is visible.
- [ ] Groq/OpenAI model lists remain gated until the current user saves a key in Settings.
- [ ] Ollama works without a cloud key; confirm the worker logs show the intended provider, model and `num_ctx`.
- [ ] A research request shows Supervisor, Collector and Analyst progress and streams the report progressively.
- [ ] Report tables render as interactive tables rather than raw Markdown; charts remain interactive.
- [ ] Research reports do not show a Save dashboard action.
- [ ] A dashboard request uses dashboard-specific progress and returns a dashboard without a research report.
- [ ] A reference image influences styling only; metrics and labels come from the dataset.
- [ ] Dashboard save, reopen, rename and delete work.
- [ ] Saved dashboard titles are data/dataset-led and do not repeat the original prompt as a subtitle.
- [ ] Sentiment endpoint and MCP sentiment tools return predictions from the bundled classical model.
- [ ] Existing conversations can be reopened and completed jobs recover their persisted results.

## Release notes

- This is a local portfolio demonstration build, not an internet-exposed multi-tenant SaaS deployment.
- `data/.secrets/user-settings.key` must be preserved across updates to decrypt saved per-user provider keys. It is deliberately excluded from source archives.
- Uploaded datasets, reference images, `.env`, database files and local model caches are not part of the source archive.
- See `docs/AI_CAPABILITIES.md` for the exact implemented GenAI/Agentic AI feature boundary.
