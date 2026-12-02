from uuid import uuid4

import pytest
from pydantic import SecretStr

from market_intelligence.core.config import Settings
from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
    ProviderCatalogue,
    ProviderModel,
)
from market_intelligence.services import user_model_context


def _catalogue() -> ModelCatalogueResponse:
    return ModelCatalogueResponse(
        default_provider="groq",
        default_model="qwen/qwen3.8-27b",
        providers=[
            ProviderCatalogue(
                provider="groq",
                configured=True,
                available=True,
                models=[
                    ProviderModel(
                        provider="groq",
                        model_id="qwen/qwen3.8-27b",
                        display_name="Qwen 3.8 27B",
                        capabilities=["text_generation", "tool_calling"],
                        supports_research=True,
                    )
                ],
            ),
            ProviderCatalogue(
                provider="ollama",
                configured=True,
                available=True,
                models=[
                    ProviderModel(
                        provider="ollama",
                        model_id="qwen3.5:9b",
                        display_name="Qwen 3.5 9B",
                        capabilities=["text_generation", "tool_calling"],
                        supports_research=True,
                    )
                ],
            ),
            ProviderCatalogue(
                provider="openai",
                configured=True,
                available=True,
                models=[
                    ProviderModel(
                        provider="openai",
                        model_id="gpt-4o",
                        display_name="GPT-4o",
                        capabilities=["text_generation", "tool_calling"],
                        supports_research=True,
                    )
                ],
            ),
        ],
    )


@pytest.mark.asyncio
async def test_unconfigured_user_uses_local_default_and_never_server_cloud_keys(
    monkeypatch,
):
    captured = {}

    async def fake_get_provider_credentials(pool, user_id):
        return []

    async def fake_get_model_catalogue(settings):
        captured["settings"] = settings
        return _catalogue()

    monkeypatch.setattr(
        user_model_context,
        "get_provider_credentials",
        fake_get_provider_credentials,
    )
    monkeypatch.setattr(
        user_model_context,
        "get_model_catalogue",
        fake_get_model_catalogue,
    )

    settings = Settings(
        _env_file=None,
        POSTGRES_PASSWORD=SecretStr("test-postgres-password"),
        groq_api_key=SecretStr("server-groq-key"),
        openai_api_key=SecretStr("server-openai-key"),
    )
    context = await user_model_context.get_user_model_context(
        settings,
        object(),
        uuid4(),
    )

    assert context.configured_providers == frozenset()
    assert captured["settings"].groq_api_key is None
    assert captured["settings"].openai_api_key is None
    assert context.catalogue.default_provider == "ollama"
    assert context.catalogue.default_model == "qwen3.5:9b"


@pytest.mark.asyncio
async def test_personal_groq_key_is_used_and_unowned_openai_key_is_removed(
    monkeypatch,
):
    captured = {}

    async def fake_get_provider_credentials(pool, user_id):
        return [{"provider": "groq", "encrypted_api_key": "encrypted-personal-key"}]

    def fake_decrypt_provider_key(settings, encrypted_value):
        assert encrypted_value == "encrypted-personal-key"
        return "personal-groq-key"

    async def fake_get_model_catalogue(settings):
        captured["settings"] = settings
        return _catalogue()

    monkeypatch.setattr(
        user_model_context,
        "get_provider_credentials",
        fake_get_provider_credentials,
    )
    monkeypatch.setattr(
        user_model_context,
        "decrypt_provider_key",
        fake_decrypt_provider_key,
    )
    monkeypatch.setattr(
        user_model_context,
        "get_model_catalogue",
        fake_get_model_catalogue,
    )

    settings = Settings(
        _env_file=None,
        POSTGRES_PASSWORD=SecretStr("test-postgres-password"),
        groq_api_key=SecretStr("server-groq-key"),
        openai_api_key=SecretStr("server-openai-key"),
    )
    context = await user_model_context.get_user_model_context(
        settings,
        object(),
        uuid4(),
    )

    assert context.configured_providers == frozenset({"groq"})
    assert captured["settings"].groq_api_key.get_secret_value() == "personal-groq-key"
    assert captured["settings"].openai_api_key is None
    assert context.catalogue.default_provider == "groq"
    assert context.catalogue.default_model == "qwen/qwen3.8-27b"
