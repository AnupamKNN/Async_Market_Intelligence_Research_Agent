import asyncio

import pytest

from market_intelligence.core.config import Settings
from market_intelligence.schemas.model_catalogue import (
    ProviderCatalogue,
    ProviderModel,
)
from market_intelligence.services import research_model_selection as selection


def _settings() -> Settings:
    return Settings.model_construct()


def _model(
    *,
    model_id: str = "qwen/qwen3.8-27b",
    capabilities: list[str] | None = None,
    supports_research: bool = True,
    available: bool = True,
    disabled_reason: str | None = None,
) -> ProviderModel:
    return ProviderModel(
        provider="groq",
        model_id=model_id,
        display_name=model_id,
        capabilities=capabilities or ["text_generation", "tool_calling", "vision"],
        supports_research=supports_research,
        available=available,
        disabled_reason=disabled_reason,
    )


def _catalogue(
    *,
    configured: bool = True,
    available: bool = True,
    models: list[ProviderModel] | None = None,
    error: str | None = None,
) -> ProviderCatalogue:
    return ProviderCatalogue(
        provider="groq",
        configured=configured,
        available=available,
        models=models or [_model()],
        error=error,
    )


def test_accepts_research_model_with_vision_when_images_are_required(monkeypatch):
    calls = []

    async def fake_get_provider_catalogue(settings, provider):
        calls.append(provider)
        return _catalogue()

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    result = asyncio.run(
        selection.validate_research_model_selection(
            _settings(),
            "groq",
            "qwen/qwen3.8-27b",
            requires_vision=True,
        )
    )

    assert result.model_id == "qwen/qwen3.8-27b"
    assert calls == ["groq"]


def test_accepts_research_model_without_vision_when_images_are_not_required(
    monkeypatch,
):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue(
            models=[
                _model(
                    model_id="openai/gpt-oss-20b",
                    capabilities=["text_generation", "tool_calling"],
                )
            ]
        )

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    result = asyncio.run(
        selection.validate_research_model_selection(
            _settings(),
            "groq",
            "openai/gpt-oss-20b",
        )
    )

    assert result.model_id == "openai/gpt-oss-20b"


def test_rejects_model_without_vision_when_images_are_required(monkeypatch):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue(
            models=[
                _model(
                    model_id="openai/gpt-oss-20b",
                    capabilities=["text_generation", "tool_calling"],
                )
            ]
        )

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    with pytest.raises(
        selection.InvalidResearchModelError,
        match="does not support image analysis",
    ):
        asyncio.run(
            selection.validate_research_model_selection(
                _settings(),
                "groq",
                "openai/gpt-oss-20b",
                requires_vision=True,
            )
        )


def test_rejects_model_that_does_not_support_research(monkeypatch):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue(
            models=[
                _model(
                    model_id="whisper-large-v3",
                    capabilities=["audio_transcription"],
                    supports_research=False,
                    disabled_reason="This is an audio transcription model.",
                )
            ]
        )

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    with pytest.raises(
        selection.InvalidResearchModelError,
        match="audio transcription",
    ):
        asyncio.run(
            selection.validate_research_model_selection(
                _settings(),
                "groq",
                "whisper-large-v3",
            )
        )


def test_rejects_unknown_model_id(monkeypatch):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue()

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    with pytest.raises(
        selection.InvalidResearchModelError,
        match="not available",
    ):
        asyncio.run(
            selection.validate_research_model_selection(
                _settings(),
                "groq",
                "unknown-model",
            )
        )


def test_rejects_unavailable_provider(monkeypatch):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue(
            available=False,
            models=[],
            error="Unable to retrieve models from Groq.",
        )

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    with pytest.raises(
        selection.ModelProviderUnavailableError,
        match="Unable to retrieve models",
    ):
        asyncio.run(
            selection.validate_research_model_selection(
                _settings(),
                "groq",
                "qwen/qwen3.8-27b",
            )
        )


def test_rejects_unconfigured_provider(monkeypatch):
    async def fake_get_provider_catalogue(settings, provider):
        return _catalogue(
            configured=False,
            available=False,
            models=[],
            error="GROQ_API_KEY is not configured.",
        )

    monkeypatch.setattr(
        selection,
        "get_provider_catalogue",
        fake_get_provider_catalogue,
    )

    with pytest.raises(
        selection.ModelProviderUnavailableError,
        match="not configured",
    ):
        asyncio.run(
            selection.validate_research_model_selection(
                _settings(),
                "groq",
                "qwen/qwen3.8-27b",
            )
        )


def test_resolve_research_model_settings_preserves_defaults_without_override():
    settings = Settings.model_construct(
        supervisor_llm_provider="groq",
        supervisor_llm_model="default-supervisor",
        collector_llm_provider="ollama",
        collector_llm_model="default-collector",
        reference_vision_llm_provider="openai",
        reference_vision_llm_model="default-vision",
    )

    effective = selection.resolve_research_model_settings(settings, {})

    assert effective is settings
    assert effective.supervisor_llm_model == "default-supervisor"
    assert effective.collector_llm_model == "default-collector"
    assert effective.reference_vision_llm_model == "default-vision"


def test_resolve_research_model_settings_applies_selection_to_all_agents():
    settings = Settings.model_construct(
        supervisor_llm_provider="groq",
        supervisor_llm_model="default-supervisor",
        collector_llm_provider="ollama",
        collector_llm_model="default-collector",
        reference_vision_llm_provider="openai",
        reference_vision_llm_model="default-vision",
    )

    effective = selection.resolve_research_model_settings(
        settings,
        {
            "model_provider": "ollama",
            "model_id": "qwen3.5:9b",
        },
    )

    assert effective is not settings

    assert effective.supervisor_llm_provider == "ollama"
    assert effective.supervisor_llm_model == "qwen3.5:9b"

    assert effective.collector_llm_provider == "ollama"
    assert effective.collector_llm_model == "qwen3.5:9b"

    assert effective.reference_vision_llm_provider == "ollama"
    assert effective.reference_vision_llm_model == "qwen3.5:9b"

    # The original shared settings must remain unchanged.
    assert settings.supervisor_llm_model == "default-supervisor"
    assert settings.collector_llm_model == "default-collector"


@pytest.mark.parametrize(
    "payload",
    [
        {"model_provider": "groq"},
        {"model_id": "qwen/qwen3.8-27b"},
        {"model_provider": "unsupported", "model_id": "some-model"},
        {"model_provider": "groq", "model_id": ""},
        {"model_provider": "groq", "model_id": "   "},
        {"model_provider": "groq", "model_id": 123},
    ],
)
def test_resolve_research_model_settings_rejects_invalid_selections(payload):
    with pytest.raises(ValueError):
        selection.resolve_research_model_settings(
            Settings.model_construct(),
            payload,
        )
