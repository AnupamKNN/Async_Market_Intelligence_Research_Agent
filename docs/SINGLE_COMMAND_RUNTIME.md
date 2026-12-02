# Single-command API and research worker runtime

For a single-instance deployment, start both the FastAPI server and the
Redis-backed research worker from one foreground command:

```bash
uv run python scripts/serve.py
```

The supervisor starts Uvicorn first, waits until the API port accepts
connections, and then starts `market_intelligence.workers.research_worker`.
Both child processes write logs to the same terminal. If either process exits
unexpectedly, the supervisor stops the other process and exits non-zero.
`Ctrl+C` and `SIGTERM` are forwarded as graceful shutdown requests.

## Runtime configuration

| Variable | Default | Purpose |
|---|---:|---|
| `HOST` | `0.0.0.0` | API bind host |
| `PORT` | `8000` | API port; deployment platforms commonly inject this |
| `API_STARTUP_TIMEOUT_SECONDS` | `90` | Maximum API startup wait |
| `CHILD_SHUTDOWN_TIMEOUT_SECONDS` | `20` | Graceful child shutdown timeout |

The runtime intentionally starts Uvicorn with one API worker. Do not add
`--reload` or multiple Uvicorn workers to this combined entrypoint. The
research worker is a separate child process with its own event loop, Redis
connection and PostgreSQL pool; it is not embedded in FastAPI's lifespan.

## Development

If the repository's existing `scripts/dev.py` is present, use it for local
development because it starts Uvicorn with auto-reload and the research worker
in the same terminal:

```bash
uv run python scripts/dev.py
```

Use `scripts/serve.py` for the production-style single-command runtime.

## Scaling note

This is a practical single-instance deployment pattern. For independently
scaling API replicas and background workers, deploy the same API and worker
commands as separate services/containers under the platform's process or
container orchestrator. Do not run this supervisor in each API replica if you
intend to scale the API without also scaling worker consumers.
