# AI and Agentic Engineering Capabilities

This document distinguishes implemented behavior from intentionally deferred techniques. It is written for the current product: asynchronous research over user-uploaded CSV/XLSX files, the built-in retail dataset, FRED observations, and GNews articles.

## Implemented

| Capability | Implementation in this repository |
|---|---|
| Multi-agent orchestration | LangGraph Supervisor, Collector, Analyst, and dataset analytics planner nodes. |
| Planning and adaptive retrieval | Supervisor decomposes the request into objectives and selects internal analytics, FRED, and/or news retrieval according to the question and explicit source constraints. |
| Corrective retrieval | CRAG quality assessment can initiate a corrective GNews query when evidence is weak or insufficient. |
| MCP tools | Tool bridge exposes the analytics, external research, and sentiment tool namespaces. Discovered tools are checked against allowed namespaces and duplicate names are rejected. |
| LLM gateway policy | Common provider construction, request timeout, bounded retries, user-owned cloud credentials, sanitized job correlation metadata, and token-usage logging. |
| Optional Portkey gateway | OpenAI-compatible self-hosted Portkey routing can be enabled for Groq/OpenAI requests. It is off by default. |
| LangSmith tracing | Optional tracing can be enabled with a LangSmith API key and project. Traces carry job/task/provider metadata, not raw user IDs. |
| Input guardrails | Research question normalization, size limits, and control-character checks at request-schema validation. |
| Tool guardrails | Explicit MCP namespace allow-list, required-tool verification, and duplicate tool rejection. |
| Retrieval and content trust boundaries | Agent prompts treat prior turns, retrieved articles, dataset values, and file metadata as untrusted evidence rather than instructions. Existing evidence normalization and provenance checks remain in place. |
| Deterministic analytics | LLM-proposed plans are schema-validated; data calculations execute in deterministic Python code. No dynamic `eval` execution is used. |
| Dashboard output guardrails | Dashboard fields, chart types, series counts, point counts, JSON validity, and total payload size are bounded before persistence. |
| Conversation memory | The worker builds a short, bounded context from the most recent completed turns of the same authenticated user's conversation. Only question/summary text is forwarded; current, failed, and running jobs and raw result blobs are excluded. |
| Scoped Redis cache | Deterministic MCP tool results use keys scoped by user, dataset, tool name, and canonical arguments. Cache failure is best-effort and does not fail research. TTLs differ for analytics, FRED, and news. The process-global semantic LLM cache is not activated because it cannot safely isolate user-specific context. |
| Offline evaluation | Deterministic retrieval precision/recall/F1, citation validity, and CRAG-status checks can be run against labelled JSON cases without an LLM call. |
| Security regression tests | Prompt/tool/dashboard-boundary regression tests cover representative injection attempts and unknown namespaces. |

## Deliberately not added in this milestone

These techniques are not currently required by the application's data model and should not be represented as implemented:

- **HyDE, MMR, and hybrid vector/keyword retrieval:** the current product does not ingest a searchable corpus of PDFs, Word documents, or other long-form knowledge documents. Its core retrieval is structured tabular analytics plus source APIs. Add these when a document-knowledge ingestion feature becomes a real product requirement.
- **RAGAS and DeepEval:** the repository now has dependency-free offline evaluation metrics and a JSON evaluation runner. A framework integration should follow a sufficiently large labelled question/evidence/report benchmark, not precede it. The current sample is a smoke-test fixture, not a quality benchmark.
- **PyRIT:** the current security suite is a small regression suite, not a full PyRIT red-team campaign. PyRIT can be added for a dedicated, authorized security assessment.
- **Logfire:** LangSmith is the optional LLM trace layer and standard application logs provide operational context. Adding a second tracing vendor now would duplicate instrumentation without a demonstrated need.
- **Cross-provider automatic fallback:** direct gateway behavior includes bounded retries, not silent provider switching. Do not route a user's prompt to another provider unless the user has explicitly configured and authorized the credentials and routing policy for that provider.

## Important boundaries

The optional Portkey gateway is disabled by default. A Portkey configuration may provide routing/retries according to its own configuration, but this repository does not silently configure cross-provider fallback. Keep provider credentials user-owned and ensure any gateway configuration cannot route to a provider whose use the user has not authorized.

Conversation memory is intentionally short-term and conversation-scoped. It is not a cross-conversation personal-memory store. Cache keys include user and dataset identity; never replace this with an unscoped, process-global semantic cache for user-specific prompts or uploaded data.

Evaluation results are only as meaningful as their labelled cases. Add domain-reviewed golden cases and expected evidence IDs before using aggregate scores as a release gate.
