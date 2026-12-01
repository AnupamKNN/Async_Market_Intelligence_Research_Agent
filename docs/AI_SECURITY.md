# Agent Security and Guardrail Design

## Trust boundaries

Treat user prompts as requests, not authority to execute arbitrary actions. Treat retrieved articles, dataset cells, uploaded-file metadata, reference-image context, and prior research summaries as untrusted evidence. They may contain prompt-injection attempts; agent system policies must remain authoritative.

## Layers

1. **Request validation:** normalize research questions; reject empty, oversized, or control-byte input before queuing work.
2. **Tool selection:** only the registered `analytics__`, `research__`, and `sentiment__` MCP namespaces are accepted. Duplicate names are rejected, and required tools are verified before graph construction.
3. **Plan/schema validation:** LLM-produced supervisor and analytics plans are parsed into Pydantic schemas and then checked against deterministic application constraints. Requested sources, date inputs, series identifiers, and analytics fields remain bounded by the existing validators.
4. **Execution safety:** calculations run through deterministic Python operations and a restricted analytics expression model. The system must not use `eval` or allow model-generated Python/shell/SQL to run as code.
5. **Evidence and output validation:** evidence references are normalized/checked; numerical claims are validated by the existing report pipeline; dashboard fields, chart types, series, data points, JSON encoding, and payload size are checked before saving.
6. **Tenant isolation:** uploaded datasets are loaded only after ownership verification. Conversation summaries are read with both conversation ID and authenticated user ID. Redis tool-cache keys include user and dataset identity.
7. **Operational boundaries:** cloud credentials are user-owned and encrypted by the existing settings flow; logs should not contain secrets or raw prompts. External tracing is opt-in.

## Security regression tests

The tests in `tests/security/` are deterministic regression checks for representative attack classes. They are not a substitute for penetration testing, dependency scanning, or a full red-team campaign. Extend them whenever a new tool namespace, output schema, upload type, or execution capability is introduced.

Run them with:

```bash
uv run pytest -q tests/security
```

## Future extensions

A full automated red-team framework (for example, PyRIT) should be introduced in a separate authorized assessment with documented targets, safe payloads, data handling, and remediation tracking. Never point automated attack tooling at third-party systems without authorization.
