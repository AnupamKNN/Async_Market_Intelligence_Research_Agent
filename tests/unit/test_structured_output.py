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
