# AI Engineering Pass — Implementation Notes

This pass consolidates the following changes into the existing application:

- Unified model construction policy in `services/llm_gateway.py`: request timeouts, bounded retries, user-owned provider credentials, optional Portkey routing, token usage logs, job/task correlation metadata, and optional LangSmith tracing.
- Layered guardrail utilities in `services/agent_guardrails.py`: request validation, MCP namespace/duplicate checks, and bounded dashboard response validation.
- Prompt trust-boundary instructions for the Supervisor, Collector, Analyst, and uploaded-dataset analytics planner.
- User-owned conversation memory with strict turn/character limits and no raw result blobs.
- Redis tool-result caching scoped by user, dataset, tool and tool arguments. The old process-global semantic cache is deliberately no longer activated.
- Offline evidence/citation/CRAG evaluation metrics, a command-line JSON runner, and security regression tests.
- Removed the nonfunctional Google sign-in option from the login/signup screen. Email/password remains the supported authentication method.

See [AI capabilities](AI_CAPABILITIES.md), [security design](AI_SECURITY.md), [gateway setup](LLM_GATEWAY.md), and [evaluation guide](EVALUATION_GUIDE.md).

## Validation to run on the target machine

```bash
uv sync
uv run pytest -q
uv run ruff check src tests scripts
cd frontend
npm ci
npm run lint
npm run build
```

Then run the evaluation smoke test from the repository root:

```bash
uv run python scripts/evaluate_agent.py tests/evaluation/sample_cases.json
```

The new isolated tests can be run directly:

```bash
uv run pytest -q \
  tests/unit/test_agent_guardrails.py \
  tests/unit/test_conversation_memory.py \
  tests/unit/test_evaluation_metrics.py \
  tests/unit/test_llm_gateway_context.py \
  tests/unit/test_scoped_tool_cache.py \
  tests/unit/test_structured_output.py \
  tests/unit/test_user_secrets.py \
  tests/security
```

No new mandatory runtime package was added in this pass. Portkey and LangSmith are optional integrations and remain disabled unless configured.
