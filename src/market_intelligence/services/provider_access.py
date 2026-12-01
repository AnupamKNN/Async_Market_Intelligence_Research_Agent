"""Per-user API-key requirements for cloud model providers."""

from __future__ import annotations

from collections.abc import Set

from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
    ProviderCatalogue,
    ProviderName,
)

CLOUD_PROVIDERS = frozenset({"groq", "openai"})


class MissingUserProviderCredentialError(ValueError):
    """Raised when a user selects a cloud provider without their own key."""


def require_personal_provider_key(
    provider: ProviderName,
    configured_providers: Set[str],
) -> None:
    """Require a saved per-user key for Groq/OpenAI, regardless of server env keys."""

    if provider in CLOUD_PROVIDERS and provider not in configured_providers:
        label = "Groq" if provider == "groq" else "OpenAI"
        raise MissingUserProviderCredentialError(
            f"Add your own {label} API key in Settings before selecting this provider."
        )


def enforce_personal_key_model_catalogue(
    catalogue: ModelCatalogueResponse,
    configured_providers: Set[str],
) -> ModelCatalogueResponse:
    """Hide cloud model lists until the signed-in user has saved their own key."""

    gated_providers: list[ProviderCatalogue] = []

    for provider in catalogue.providers:
        if provider.provider in CLOUD_PROVIDERS and provider.provider not in configured_providers:
            label = "Groq" if provider.provider == "groq" else "OpenAI"
            gated_providers.append(
                provider.model_copy(
                    update={
                        "configured": False,
                        "available": False,
                        "models": [],
                        "error": (
                            f"Add your own {label} API key in Settings to load its model list."
                        ),
                    }
                )
            )
        else:
            gated_providers.append(provider)

    def provider_has_research_model(provider_name: ProviderName) -> bool:
        provider = next(
            (item for item in gated_providers if item.provider == provider_name),
            None,
        )
        return bool(
            provider
            and provider.configured
            and provider.available
            and any(model.available and model.supports_research for model in provider.models)
        )

    default_provider = catalogue.default_provider
    default_model = catalogue.default_model

    if not provider_has_research_model(default_provider):
        # Prefer local inference for a fresh account. Cloud providers are used
        # only after that user has saved their own credentials.
        for candidate in ("ollama", "groq", "openai"):
            provider = next(
                (item for item in gated_providers if item.provider == candidate),
                None,
            )
            if not provider or not provider.configured or not provider.available:
                continue
            model = next(
                (item for item in provider.models if item.available and item.supports_research),
                None,
            )
            if model:
                default_provider = provider.provider
                default_model = model.model_id
                break

    return catalogue.model_copy(
        update={
            "default_provider": default_provider,
            "default_model": default_model,
            "providers": gated_providers,
        }
    )
