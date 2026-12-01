from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from market_intelligence.api.app import app
from market_intelligence.api.v1.dependencies import get_authenticated_session
from market_intelligence.api.v1.endpoints import models as models_endpoint
from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
    ProviderCatalogue,
    ProviderModel,
)
from market_intelligence.services.provider_access import enforce_personal_key_model_catalogue


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authenticated_session():
    user_id = uuid4()

    async def override_session():
        return {
            "user_id": user_id,
        }

    app.dependency_overrides[get_authenticated_session] = override_session

    yield user_id

    app.dependency_overrides.pop(get_authenticated_session, None)


def make_model_catalogue() -> ModelCatalogueResponse:
    """Build a representative catalogue without external API calls."""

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
                        owned_by="Alibaba",
                        capabilities=[
                            "text_generation",
                            "vision",
                            "tool_calling",
                        ],
                        supports_research=True,
                        preview=True,
                    ),
                    ProviderModel(
                        provider="groq",
                        model_id="whisper-large-v3",
                        display_name="Whisper Large V3",
                        owned_by="Groq",
                        capabilities=["audio_transcription"],
                        supports_research=False,
                        disabled_reason=(
                            "This model is specialized for audio transcription."
                        ),
                    ),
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
                        display_name="qwen3.5:9b",
                        owned_by="Ollama (local)",
                        capabilities=[
                            "completion",
                            "vision",
                            "tools",
                        ],
                        supports_research=True,
                    ),
                ],
            ),
            ProviderCatalogue(
                provider="openai",
                configured=False,
                available=False,
                models=[],
                error="OPENAI_API_KEY is not configured.",
            ),
        ],
    )


def test_list_models_returns_catalogue_for_authenticated_user(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    """Users without cloud keys receive local models and gated cloud catalogues."""

    user_id = authenticated_session
    captured = {}

    expected_catalogue = make_model_catalogue()

    async def fake_get_user_model_context(settings, pool, requested_user_id):
        captured["settings"] = settings
        captured["user_id"] = requested_user_id
        return SimpleNamespace(
            catalogue=enforce_personal_key_model_catalogue(expected_catalogue, set())
        )

    monkeypatch.setattr(
        models_endpoint,
        "get_user_model_context",
        fake_get_user_model_context,
    )

    response = client.get("/api/v1/models")

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["default_provider"] == "ollama"
    assert payload["default_model"] == "qwen3.5:9b"

    providers = {
        provider["provider"]: provider
        for provider in payload["providers"]
    }

    assert set(providers) == {"groq", "ollama", "openai"}

    # Groq catalogue
    groq = providers["groq"]

    assert groq["configured"] is False
    assert groq["available"] is False
    assert groq["models"] == []
    assert "Add your own Groq API key" in groq["error"]

    # Ollama catalogue
    ollama = providers["ollama"]

    assert ollama["available"] is True
    assert ollama["models"][0]["model_id"] == "qwen3.5:9b"

    # OpenAI can be unavailable without affecting other providers.
    openai = providers["openai"]

    assert openai["configured"] is False
    assert openai["available"] is False
    assert openai["models"] == []

    assert captured["settings"] is app.state.settings
    assert captured["user_id"] == user_id

    # Ensure actual provider credentials are never exposed.
    assert "groq-test-key" not in response.text
    assert "openai-test-key" not in response.text

    assert user_id is not None


def test_list_models_rejects_missing_authentication(
    client: TestClient,
) -> None:
    """Unauthenticated users cannot access provider model information."""

    client.cookies.delete("mi_session")

    response = client.get("/api/v1/models")

    assert response.status_code == 401


def test_list_models_hides_internal_errors(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    """Unexpected catalogue errors must not expose internal details."""

    async def fake_get_user_model_context(*args, **kwargs):
        raise RuntimeError("Internal provider credentials or connection details.")

    monkeypatch.setattr(
        models_endpoint,
        "get_user_model_context",
        fake_get_user_model_context,
    )

    response = client.get("/api/v1/models")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to retrieve the model catalogue."
    )

    assert "Internal provider credentials" not in response.text