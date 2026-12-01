import pytest

from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
    ProviderCatalogue,
    ProviderModel,
)
from market_intelligence.services.provider_access import (
    MissingUserProviderCredentialError,
    enforce_personal_key_model_catalogue,
    require_personal_provider_key,
)


def _model(provider: str, model_id: str) -> ProviderModel:
    return ProviderModel(
        provider=provider,
        model_id=model_id,
        display_name=model_id,
        capabilities=["text_generation", "tool_calling"],
        supports_research=True,
        available=True,
    )


def _catalogue() -> ModelCatalogueResponse:
    return ModelCatalogueResponse(
        default_provider="groq",
        default_model="qwen/qwen3.8-27b",
        providers=[
            ProviderCatalogue(
                provider="groq",
                configured=True,
                available=True,
                models=[_model("groq", "qwen/qwen3.8-27b")],
            ),
            ProviderCatalogue(
                provider="ollama",
                configured=True,
                available=True,
                models=[_model("ollama", "qwen3.5:9b")],
            ),
            ProviderCatalogue(
                provider="openai",
                configured=True,
                available=True,
                models=[_model("openai", "gpt-4o")],
            ),
        ],
    )


def test_cloud_provider_requires_a_personal_key():
    with pytest.raises(MissingUserProviderCredentialError, match="Groq API key"):
        require_personal_provider_key("groq", set())

    with pytest.raises(MissingUserProviderCredentialError, match="OpenAI API key"):
        require_personal_provider_key("openai", set())


def test_ollama_does_not_require_a_personal_cloud_key():
    require_personal_provider_key("ollama", set())


def test_cloud_models_are_hidden_without_personal_keys_and_default_moves_local():
    gated = enforce_personal_key_model_catalogue(_catalogue(), set())

    groq = next(item for item in gated.providers if item.provider == "groq")
    openai = next(item for item in gated.providers if item.provider == "openai")

    assert not groq.configured
    assert not groq.available
    assert groq.models == []
    assert "Settings" in (groq.error or "")
    assert not openai.configured
    assert openai.models == []
    assert gated.default_provider == "ollama"
    assert gated.default_model == "qwen3.5:9b"


def test_user_configured_cloud_provider_remains_available():
    gated = enforce_personal_key_model_catalogue(_catalogue(), {"groq"})

    groq = next(item for item in gated.providers if item.provider == "groq")
    openai = next(item for item in gated.providers if item.provider == "openai")

    assert groq.configured
    assert groq.available
    assert len(groq.models) == 1
    assert not openai.configured
    assert gated.default_provider == "groq"
