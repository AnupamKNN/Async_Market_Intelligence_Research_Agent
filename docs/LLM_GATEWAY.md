# LLM Gateway and Observability Setup

## Default behavior

The app uses the authenticated user's effective provider settings. Ollama can run locally; Groq and OpenAI calls require the user's own API key configured in Settings. The backend does not intentionally fall back to a shared `.env` cloud key when per-user credential enforcement is active.

Common policy is applied by `services/llm_gateway.py`:

- request timeout: `LLM_REQUEST_TIMEOUT_SECONDS` (default `120`, allowed `10`–`600`)
- provider retry count: `LLM_MAX_RETRIES` (default `2`, allowed `0`–`5`); `2` means at most three total attempts
- retry policy is shared by Ollama, Groq, and OpenAI structured-output calls; it retries timeout/connection failures, HTTP 408/429, and HTTP 5xx responses with exponential jitter, but not schema/validation failures
- orchestration time budgets account for each request attempt and bounded exponential-jitter backoff, so a normal retry is not immediately cancelled by the outer node timeout
- job/task/provider correlation metadata for LangChain invocations
- usage logging without prompt text or raw user IDs

These are bounded retries for a request, not a cross-provider failover policy. The selected provider remains fixed for the job; an exhausted retry budget is surfaced as a provider failure.

## Optional self-hosted Portkey

Portkey is optional. It is disabled unless `PORTKEY_ENABLED=true` is set. For a local OSS gateway, start the Portkey gateway using its current official installation instructions and confirm that its OpenAI-compatible endpoint is reachable. The default local URL configured in the app is `http://127.0.0.1:8787/v1`.

Add to `.env`:

```dotenv
PORTKEY_ENABLED=true
PORTKEY_BASE_URL=http://127.0.0.1:8787/v1
# Optional Portkey config ID, only when you have configured one in the gateway:
PORTKEY_CONFIG_ID=
```

When enabled, the app routes Groq/OpenAI-compatible requests through Portkey and passes the selected provider's user-owned API key as the upstream authorization key, along with the provider header. Local plain HTTP is accepted only for loopback addresses; remote gateway URLs must use HTTPS.

Do not add provider credentials to a shared Portkey config for this app unless users have explicitly consented to that credential arrangement. Do not configure a fallback provider unless the corresponding user-authorized credential is available to the request. Turn `PORTKEY_ENABLED` off to return to direct provider calls.

Official references: [Portkey AI Gateway](https://portkey.ai/docs/integrations/llms) and [Portkey open-source gateway](https://github.com/Portkey-AI/gateway).

## Optional LangSmith tracing

Add to `.env`:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_PROJECT=async-market-intelligence
```

Keep `LANGSMITH_TRACING=false` (or unset) to disable it. Traces include job identifiers, a hashed user reference, task mode, provider, and model metadata. LLM tracing can capture prompts and model inputs/outputs depending on integration behavior and account settings; enable it only after reviewing your privacy/data-handling requirements. Do not commit `.env` or API keys.

Official references: [LangSmith tracing configuration](https://docs.smith.langchain.com/observability/how_to_guides/trace_with_langchain).

## Operational checks

1. Run one small research job with tracing disabled and verify it completes using the selected provider.
2. Enable LangSmith and confirm a trace appears in the configured project with a job correlation value.
3. Enable Portkey only after the local gateway is running; verify the request reaches the selected provider.
4. Stop the gateway and verify a useful provider error is surfaced; the application must not switch to another provider silently.
5. Review logs and traces to confirm they do not expose API keys or raw user identifiers.
