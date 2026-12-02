# Portfolio demonstration runbook

This runbook is designed for a short Fiverr/Upwork walkthrough. It uses the bundled synthetic retail dataset and local inference by default.

## Before the walkthrough

1. Start PostgreSQL and Redis. If your existing PostgreSQL already hosts `market_intelligence`, start only the Compose Redis service.
2. Copy `.env.example` to `.env` and set the database credentials and local service addresses.
3. Start Ollama and make sure the configured model is available (`ollama pull qwen3.5:9b`). You can select another installed Ollama, Groq or OpenAI model in the Workspace.
4. Run `uv sync`, then `uv run scripts/dev.py` from the repository root.
5. In a second terminal, run `cd frontend && npm ci && npm run dev`.
6. Open `http://127.0.0.1:5173`, register a demo account and open the Workspace.

FRED and GNews credentials are optional. Without them, demonstrate internal dataset analytics and clearly show that external evidence is unavailable. Do not present missing external data as retrieved evidence.

## Recommended walkthrough

### Upload and analyze

Upload `examples/retail_sales_demo.csv`. This synthetic dataset contains monthly retail transactions across products, categories, regions and sales channels, including negative quantity rows to represent returns or adjustments.

Use this prompt:

> Analyze the retail dataset. Summarize net line value, order volume and quantity trends over time. Compare performance by region, product category and sales channel. Identify the strongest segments and any unusual patterns. Explain limitations and recommend practical follow-up analyses.

Choose an available local Ollama model for a repeatable demonstration. If you demonstrate a cloud provider, explain that account quotas and service availability are external to the application.

### Show the research experience

While the job runs, show the asynchronous progress updates. After completion, review the report, objective assessments, deterministic dataset analytics and interactive charts. Use hover, zoom, pan, legend controls and point selection.

### Generate and save a dashboard

Choose **Save dashboard** on the completed result. Open **Saved dashboards** and demonstrate KPI cards, available dimension filters, chart/table filtering, chart-point cross-filtering, rename, reopen and delete.

### Demonstrate reference-image styling

Start another research request and attach or paste a dashboard reference image in the Workspace. Explain that the image is a visual-design reference, not a data source. The resulting design specification guides the dashboard palette and chart styling; analytical values still come from the dataset and validated research workflow.

## What to emphasize to clients

- Natural-language instructions are converted into validated analytics plans rather than executable model-generated code.
- Numerical metrics and chart specifications are computed deterministically.
- Research agents assess objective coverage and retain source identifiers for traceability.
- The dashboard is saved as a snapshot of a completed research result, so it can be reopened independently of the original live job.
- The model provider is selectable; the research and analytics workflow is not tied to one cloud vendor.

## Demo-data disclaimer

`examples/retail_sales_demo.csv` is synthetic demonstration data. It does not represent a real company, customer base, market or financial result.
