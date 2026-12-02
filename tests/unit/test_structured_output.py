import json
from types import SimpleNamespace

import pytest

from market_intelligence.schemas.dataset_analytics import DatasetAnalyticsPlan
from market_intelligence.services.structured_output import (
    StructuredOutputError,
    invoke_structured_output,
    normalize_structured_response,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["ollama", "groq", "openai"])
async def test_provider_adapter_returns_dictionary(provider):
    expected = {
        "aggregations": [{"name": "total_rows", "operation": "count"}],
        "rationale": "Count dataset records.",
    }
    calls = {}

    class FakeRunnable:
        async def ainvoke(self, messages):
            if provider == "ollama":
                return SimpleNamespace(
                    content=json.dumps(expected),
                    tool_calls=[],
                    response_metadata={"done_reason": "stop"},
                )
            return {
                "raw": None,
                "parsed": expected,
                "parsing_error": None,
            }

    class FakeModel:
        def bind(self, **kwargs):
            calls["format"] = kwargs["format"]
            return FakeRunnable()

        def with_structured_output(
            self,
            schema,
            *,
            method,
            include_raw=False,
        ):
            calls["schema"] = schema
            calls["method"] = method
            calls["include_raw"] = include_raw
            return FakeRunnable()

    result = await invoke_structured_output(
        FakeModel(),
        DatasetAnalyticsPlan,
        [],
        provider,
    )

    assert result == expected
    assert isinstance(result, dict)

    if provider == "ollama":
        assert calls["format"] == DatasetAnalyticsPlan.model_json_schema()
    else:
        assert calls["schema"] == DatasetAnalyticsPlan.model_json_schema()
        assert calls["method"] == "function_calling"
        assert calls["include_raw"] is True


def test_normalizer_rejects_empty_response():
    response = SimpleNamespace(
        content="",
        tool_calls=[],
        response_metadata={"finish_reason": "stop"},
    )

    with pytest.raises(StructuredOutputError, match="empty structured response"):
        normalize_structured_response(response, "groq")


@pytest.mark.asyncio
async def test_retry_policy_retries_transient_failure_with_bounded_attempts():
    expected = {
        "aggregations": [{"name": "total_rows", "operation": "count"}],
        "rationale": "Count dataset records.",
    }
    calls = {"attempts": 0}

    class FakeRunnable:
        async def ainvoke(self, messages):
            calls["attempts"] += 1
            if calls["attempts"] == 1:
                raise TimeoutError("Provider timed out once.")
            return {"parsed": expected, "raw": None, "parsing_error": None}

    class FakeModel:
        def with_structured_output(self, schema, *, method, include_raw=False):
            return FakeRunnable()

    result = await invoke_structured_output(
        FakeModel(),
        DatasetAnalyticsPlan,
        [],
        "groq",
        max_retries=2,
    )

    assert result == expected
    assert calls["attempts"] == 2


@pytest.mark.asyncio
async def test_retry_policy_stops_after_configured_attempt_limit():
    calls = {"attempts": 0}

    class FakeRunnable:
        async def ainvoke(self, messages):
            calls["attempts"] += 1
            raise TimeoutError("Provider remains unavailable.")

    class FakeModel:
        def with_structured_output(self, schema, *, method, include_raw=False):
            return FakeRunnable()

    with pytest.raises(TimeoutError, match="remains unavailable"):
        await invoke_structured_output(
            FakeModel(),
            DatasetAnalyticsPlan,
            [],
            "groq",
            max_retries=2,
        )

    # Two retries means at most three total attempts.
    assert calls["attempts"] == 3


def test_retry_policy_retries_transient_http_statuses_only():
    from market_intelligence.services.structured_output import _is_retryable_llm_error

    class StatusError(Exception):
        def __init__(self, status_code):
            super().__init__(f"status {status_code}")
            self.status_code = status_code

    assert _is_retryable_llm_error(StatusError(408)) is True
    assert _is_retryable_llm_error(StatusError(429)) is True
    assert _is_retryable_llm_error(StatusError(503)) is True
    assert _is_retryable_llm_error(StatusError(400)) is False


def test_retry_policy_rejects_invalid_retry_count():
    class FakeModel:
        def with_structured_output(self, schema, *, method, include_raw=False):
            return object()

    with pytest.raises(ValueError, match="max_retries"):
        import asyncio

        asyncio.run(
            invoke_structured_output(
                FakeModel(), DatasetAnalyticsPlan, [], "groq", max_retries=6
            )
        )
