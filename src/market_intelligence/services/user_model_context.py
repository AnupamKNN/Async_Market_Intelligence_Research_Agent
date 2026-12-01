"""Resolve a signed-in user's safe, effective model configuration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import SecretStr

from market_intelligence.core.config import Settings
from market_intelligence.db.repositories.user_settings import get_provider_credentials
from market_intelligence.schemas.model_catalogue import ModelCatalogueResponse
from market_intelligence.services.model_catalogue import get_model_catalogue
from market_intelligence.services.provider_access import enforce_personal_key_model_catalogue
from market_intelligence.services.user_secrets import decrypt_provider_key


@dataclass(frozen=True, slots=True)
class UserModelContext:
    """Model catalogue and credentials resolved for one authenticated user."""

    settings: Settings
    configured_providers: frozenset[str]
    catalogue: ModelCatalogueResponse


async def get_user_model_context(
    settings: Settings,
    pool: Any,
    user_id: UUID,
) -> UserModelContext:
    """Load per-user keys and return a catalogue that never uses shared cloud keys.

    When a user has not saved a Groq/OpenAI key, those server-level credentials
    are removed from the settings used for discovery. The resulting catalogue
    selects an available local provider where possible.
    """

    records = await get_provider_credentials(pool, user_id)
    configured_providers = frozenset(record["provider"] for record in records)

    updates: dict[str, Any] = {}
    for record in records:
        provider = record["provider"]
        if provider not in {"groq", "openai"}:
            continue
        updates[f"{provider}_api_key"] = SecretStr(
            decrypt_provider_key(settings, record["encrypted_api_key"])
        )

    # Server-level cloud credentials must never silently act as a user's key.
    for provider in ("groq", "openai"):
        if provider not in configured_providers:
            updates[f"{provider}_api_key"] = None

    user_settings = settings.model_copy(update=updates) if updates else settings
    catalogue = await get_model_catalogue(user_settings)
    safe_catalogue = enforce_personal_key_model_catalogue(
        catalogue,
        configured_providers,
    )

    return UserModelContext(
        settings=user_settings,
        configured_providers=configured_providers,
        catalogue=safe_catalogue,
    )
