"""Validation of user-selected models for research execution."""

from market_intelligence.core.config import Settings
from market_intelligence.schemas.model_catalogue import ProviderModel, ProviderName
from market_intelligence.services.model_catalogue import get_provider_catalogue


class ModelProviderUnavailableError(RuntimeError):
    """Raised when the selected provider cannot currently be reached."""


class InvalidResearchModelError(ValueError):
    """Raised when a model is missing or incompatible with research."""


async def validate_research_model_selection(
    settings: Settings,
    provider: ProviderName,
    model_id: str,
    *,
    requires_vision: bool = False,
) -> ProviderModel:
    """Verify that a selected provider model supports the requested workflow."""

    catalogue = await get_provider_catalogue(settings, provider)

    if not catalogue.configured or not catalogue.available:
        raise ModelProviderUnavailableError(
            catalogue.error or f"The {provider} provider is currently unavailable."
        )

    selected_model = next(
        (model for model in catalogue.models if model.model_id == model_id),
        None,
    )

    if selected_model is None or not selected_model.available:
        raise InvalidResearchModelError(
            "The selected model is not available from this provider."
        )

    if not selected_model.supports_research:
        raise InvalidResearchModelError(
            selected_model.disabled_reason
            or "The selected model does not support the research workflow."
        )

    if requires_vision and "vision" not in selected_model.capabilities:
        raise InvalidResearchModelError(
            "The selected model does not support image analysis. "
            "Choose a vision-capable model or remove the reference images."
        )

    return selected_model


def resolve_research_model_settings(
    settings: Settings,
    request_payload: dict[str, object],
) -> Settings:
    """Apply a persisted model selection to all research model settings."""

    provider = request_payload.get("model_provider")
    model_id = request_payload.get("model_id")

    # Jobs without an explicit selection retain the configured defaults.
    if provider is None and model_id is None:
        return settings

    if provider not in {"ollama", "groq", "openai"}:
        raise ValueError("Research job contains an invalid model provider.")

    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("Research job contains an invalid model ID.")

    selected_model = model_id.strip()

    return settings.model_copy(
        update={
            "supervisor_llm_provider": provider,
            "supervisor_llm_model": selected_model,
            "collector_llm_provider": provider,
            "collector_llm_model": selected_model,
            "reference_vision_llm_provider": provider,
            "reference_vision_llm_model": selected_model,
        }
    )
