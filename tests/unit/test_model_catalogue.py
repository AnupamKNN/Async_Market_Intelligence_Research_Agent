import asyncio

import httpx
import pytest
from pydantic import SecretStr

from market_intelligence.core.config import Settings
from market_intelligence.services.model_catalogue import (
    _classify_openai_model,
    get_model_catalogue,
)


def _settings() -> Settings:
    """Build isolated test settings without relying on .env."""

    return Settings.model_construct(
        groq_api_key=SecretStr("groq-test-key"),
        openai_api_key=SecretStr("openai-test-key"),
        ollama_base_url="http://localhost:11434",
        supervisor_llm_provider="groq",
        supervisor_llm_model="qwen/qwen3.8-27b",
    )


def _mock_handler(request: httpx.Request) -> httpx.Response:
    """Return simulated provider responses."""

    if request.url.host == "api.groq.com":
        assert request.headers.get("Authorization") == "Bearer groq-test-key"

        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "qwen/qwen3.8-27b",
                        "owned_by": "Alibaba",
                        "context_window": 131072,
                    },
                    {
                        "id": "openai/gpt-oss-20b",
                        "owned_by": "OpenAI",
                    },
                    {
                        "id": "whisper-large-v3",
                        "owned_by": "Groq",
                    },
                    {
                        "id": "canopylabs/orpheus-v1-english",
                        "owned_by": "Canopy Labs",
                    },
                ]
            },
        )

    if request.url.host == "localhost":
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "name": "qwen3.5:9b",
                        "size": 5000000000,
                        "capabilities": [
                            "completion",
                            "vision",
                            "tools",
                            "thinking",
                        ],
                    },
                    {
                        "name": "qwen2.5:7b",
                        "size": 4000000000,
                        "capabilities": [
                            "completion",
                            "tools",
                        ],
                    },
                    {
                        "name": "qwen3-embedding:4b",
                        "size": 2000000000,
                        "capabilities": [
                            "embedding",
                            "tools",
                        ],
                    },
                ]
            },
        )

    if request.url.host == "api.openai.com":
        assert request.headers.get("Authorization") == "Bearer openai-test-key"

        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "gpt-4o",
                        "owned_by": "openai",
                    },
                    {
                        "id": "text-embedding-3-large",
                        "owned_by": "openai",
                    },
                    {
                        "id": "whisper-1",
                        "owned_by": "openai",
                    },
                    {
                        "id": "unknown-model-family",
                        "owned_by": "openai",
                    },
                ]
            },
        )

    return httpx.Response(404)


def test_model_catalogue_discovers_all_providers_and_classifies_models():
    """Verify discovery, provider classification and embedding exclusion."""

    transport = httpx.MockTransport(_mock_handler)

    catalogue = asyncio.run(
        get_model_catalogue(
            _settings(),
            transport=transport,
        )
    )

    providers = {
        provider.provider: provider
        for provider in catalogue.providers
    }

    assert set(providers) == {"groq", "ollama", "openai"}

    assert catalogue.default_provider == "groq"
    assert catalogue.default_model == "qwen/qwen3.8-27b"

    # Groq
    groq = providers["groq"]

    assert groq.configured is True
    assert groq.available is True

    groq_models = {
        model.model_id: model
        for model in groq.models
    }

    assert len(groq_models) == 4

    qwen = groq_models["qwen/qwen3.8-27b"]

    assert qwen.supports_research is True
    assert qwen.preview is True
    assert "vision" in qwen.capabilities
    assert "tool_calling" in qwen.capabilities

    assert (
        groq_models["openai/gpt-oss-20b"].supports_research
        is True
    )

    whisper = groq_models["whisper-large-v3"]

    assert whisper.supports_research is False
    assert "audio_transcription" in whisper.capabilities

    # Ollama
    ollama = providers["ollama"]

    assert ollama.configured is True
    assert ollama.available is True

    ollama_models = {
        model.model_id: model
        for model in ollama.models
    }

    assert set(ollama_models) == {
        "qwen3.5:9b",
        "qwen2.5:7b",
    }

    local_vision_model = ollama_models["qwen3.5:9b"]

    assert local_vision_model.supports_research is True
    assert "vision" in local_vision_model.capabilities

    # OpenAI
    openai = providers["openai"]

    assert openai.configured is True
    assert openai.available is True

    openai_models = {
        model.model_id: model
        for model in openai.models
    }

    assert len(openai_models) == 4

    assert openai_models["gpt-4o"].supports_research is True
    assert "vision" in openai_models["gpt-4o"].capabilities

    assert (
        openai_models["text-embedding-3-large"].supports_research
        is False
    )

    assert (
        openai_models["unknown-model-family"].supports_research
        is False
    )


def test_provider_failure_does_not_interrupt_other_catalogues():
    """A failing provider must not prevent discovery from other providers."""

    def failing_groq_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return httpx.Response(401)

        if request.url.host == "localhost":
            return httpx.Response(200, json={"models": []})

        if request.url.host == "api.openai.com":
            return httpx.Response(200, json={"data": []})

        return httpx.Response(404)

    transport = httpx.MockTransport(failing_groq_handler)

    catalogue = asyncio.run(
        get_model_catalogue(
            _settings(),
            transport=transport,
        )
    )

    providers = {
        provider.provider: provider
        for provider in catalogue.providers
    }

    assert providers["groq"].configured is True
    assert providers["groq"].available is False
    assert providers["groq"].error is not None
    assert providers["groq"].models == []

    assert providers["ollama"].available is True
    assert providers["openai"].available is True

@pytest.mark.parametrize(
    ("model_id", "expected_capability"),
    [
        ("gpt-4o-mini-transcribe", "audio_transcription"),
        ("gpt-4o-transcribe", "audio_transcription"),
        ("gpt-4o-transcribe-diarize", "audio_transcription"),
        ("gpt-4o-mini-tts", "audio_generation"),
        ("gpt-4o-mini-tts-2025-03-20", "audio_generation"),
        ("gpt-realtime-2.1", "realtime_audio"),
        ("gpt-image-2", "image_generation"),
        ("omni-moderation-latest", "moderation"),
        ("text-embedding-3-large", "embeddings"),
        ("gpt-5.3-codex", "coding"),
    ],
)
def test_openai_specialized_models_are_not_research_compatible(
    model_id: str,
    expected_capability: str,
):
    capabilities, supports_research, disabled_reason = (
        _classify_openai_model(model_id)
    )

    assert expected_capability in capabilities
    assert supports_research is False
    assert disabled_reason is not None


@pytest.mark.parametrize(
    "model_id",
    [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4o-2024-08-06",
        "gpt-4.1",
        "gpt-4.1-mini",
        "gpt-5",
        "gpt-5-mini",
        "gpt-5.4-mini",
        "gpt-5.5",
        "o3",
        "o3-2025-04-16",
    ],
)
def test_openai_approved_research_models_are_compatible(
    model_id: str,
):
    capabilities, supports_research, disabled_reason = (
        _classify_openai_model(model_id)
    )

    assert supports_research is True
    assert "text_generation" in capabilities
    assert "tool_calling" in capabilities
    assert disabled_reason is None


@pytest.mark.parametrize(
    "model_id",
    [
        "gpt-5.6-luna",
        "gpt-5.6-sol",
        "gpt-5-search-api",
        "unknown-model-family",
    ],
)
def test_openai_unverified_models_remain_disabled(
    model_id: str,
):
    capabilities, supports_research, disabled_reason = (
        _classify_openai_model(model_id)
    )

    assert capabilities == []
    assert supports_research is False
    assert disabled_reason is not None