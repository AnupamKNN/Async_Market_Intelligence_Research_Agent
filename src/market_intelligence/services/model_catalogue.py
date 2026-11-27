"""Dynamic model discovery across Groq, Ollama and OpenAI."""

import asyncio
import logging
from datetime import date
from typing import Any

import httpx

from market_intelligence.core.config import Settings
from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
    ProviderCatalogue,
    ProviderModel,
    ProviderName,
)

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 15.0

GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"

# Research agents require both normal text generation and tool calling.
GROQ_RESEARCH_MODELS = {
    "qwen/qwen3.8-27b": [
        "text_generation",
        "vision",
        "tool_calling",
    ],
    "openai/gpt-oss-20b": [
        "text_generation",
        "tool_calling",
    ],
    "openai/gpt-oss-120b": [
        "text_generation",
        "tool_calling",
    ],
}

OPENAI_RESEARCH_PREFIXES = (
    "gpt-4o",
    "gpt-4.1",
    "gpt-5",
    "o1",
    "o3",
    "o4",
)


def _secret_value(value: Any) -> str | None:
    """Return a configured secret without exposing it."""

    if value is None:
        return None

    secret = value.get_secret_value()

    return secret.strip() or None


def _display_name(model_id: str) -> str:
    """Return a friendly display name for known models."""

    known_names = {
        "qwen/qwen3.8-27b": "Qwen 3.8 27B",
        "openai/gpt-oss-20b": "GPT-OSS 20B",
        "openai/gpt-oss-120b": "GPT-OSS 120B",
        "whisper-large-v3": "Whisper Large V3",
        "whisper-large-v3-turbo": "Whisper Large V3 Turbo",
    }

    return known_names.get(model_id, model_id)


def _failure(
    provider: str,
    *,
    configured: bool,
    message: str,
) -> ProviderCatalogue:
    """Return a safe provider failure response."""

    return ProviderCatalogue(
        provider=provider,
        configured=configured,
        available=False,
        error=message,
    )


async def _fetch_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Fetch and validate a JSON object from a provider."""

    response = await client.get(url, headers=headers)
    response.raise_for_status()

    payload = response.json()

    if not isinstance(payload, dict):
        raise ValueError("Provider returned an invalid response.")

    return payload


async def _load_groq_models(
    client: httpx.AsyncClient,
    settings: Settings,
) -> ProviderCatalogue:
    """Retrieve all models available through the configured Groq account."""

    api_key = _secret_value(settings.groq_api_key)

    if api_key is None:
        return _failure(
            "groq",
            configured=False,
            message="GROQ_API_KEY is not configured.",
        )

    try:
        payload = await _fetch_json(
            client,
            GROQ_MODELS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
        )

        raw_models = payload.get("data", [])

        if not isinstance(raw_models, list):
            raise ValueError("Groq returned an invalid model list.")

        models = []

        for item in raw_models:
            if not isinstance(item, dict):
                continue

            model_id = item.get("id")

            if not isinstance(model_id, str) or not model_id.strip():
                continue

            normalized_id = model_id.casefold()

            capabilities = list(GROQ_RESEARCH_MODELS.get(model_id, []))

            if not capabilities:
                if "whisper" in normalized_id:
                    capabilities = ["audio_transcription"]
                elif "orpheus" in normalized_id:
                    capabilities = ["audio_generation"]
                elif "prompt-guard" in normalized_id or "safeguard" in normalized_id:
                    capabilities = ["moderation"]
                else:
                    capabilities = ["text_generation"]

            active = item.get("active", True) is not False
            research_supported = (
                model_id in GROQ_RESEARCH_MODELS and active
            )

            disabled_reason = None

            if not active:
                disabled_reason = "This provider model is currently inactive."
            elif not research_supported:
                disabled_reason = (
                    "This model is listed by Groq, but its compatibility "
                    "with the research agents has not been verified."
                )

            models.append(
                ProviderModel(
                    provider="groq",
                    model_id=model_id,
                    display_name=_display_name(model_id),
                    owned_by=item.get("owned_by"),
                    capabilities=capabilities,
                    supports_research=research_supported,
                    disabled_reason=disabled_reason,
                    available=active,
                    preview=model_id == "qwen/qwen3.8-27b",
                    context_window=item.get("context_window"),
                )
            )

        models.sort(
            key=lambda model: (
                not model.supports_research,
                model.display_name.casefold(),
            )
        )

        return ProviderCatalogue(
            provider="groq",
            configured=True,
            available=True,
            models=models,
        )

    except Exception:
        logger.exception("Unable to retrieve the Groq model catalogue.")

        return _failure(
            "groq",
            configured=True,
            message="Unable to retrieve models from Groq.",
        )


async def _load_ollama_models(
    client: httpx.AsyncClient,
    settings: Settings,
) -> ProviderCatalogue:
    """Retrieve installed Ollama models and exclude embedding models."""

    try:
        base_url = settings.ollama_base_url.rstrip("/")

        payload = await _fetch_json(
            client,
            f"{base_url}/api/tags",
        )

        raw_models = payload.get("models", [])

        if not isinstance(raw_models, list):
            raise ValueError("Ollama returned an invalid model list.")

        models = []

        for item in raw_models:
            if not isinstance(item, dict):
                continue

            model_id = item.get("name") or item.get("model")

            if not isinstance(model_id, str) or not model_id.strip():
                continue

            details = item.get("details") or {}
            capabilities_value = item.get("capabilities") or []

            capabilities = [
                capability
                for capability in capabilities_value
                if isinstance(capability, str)
            ]

            # Exclude embedding models, including models that combine
            # embedding and generation capabilities.
            if (
                "embedding" in capabilities
                or "embed" in model_id.casefold()
            ):
                continue

            # Ollama explicitly advertises tool-calling support in
            # its model capabilities.
            supports_research = "tools" in capabilities

            disabled_reason = None

            if not supports_research:
                disabled_reason = (
                    "This model does not advertise tool-calling support "
                    "required by the research agents."
                )

            models.append(
                ProviderModel(
                    provider="ollama",
                    model_id=model_id,
                    display_name=model_id,
                    owned_by="Ollama (local)",
                    capabilities=capabilities,
                    supports_research=supports_research,
                    disabled_reason=disabled_reason,
                    available=True,
                    context_window=details.get("context_length"),
                    size_bytes=item.get("size"),
                    modified_at=item.get("modified_at"),
                )
            )

        models.sort(
            key=lambda model: (
                not model.supports_research,
                model.display_name.casefold(),
            )
        )

        return ProviderCatalogue(
            provider="ollama",
            configured=True,
            available=True,
            models=models,
        )

    except Exception:
        logger.exception("Unable to retrieve the Ollama model catalogue.")

        return _failure(
            "ollama",
            configured=True,
            message="Unable to retrieve models from Ollama.",
        )


def _classify_openai_model(
    model_id: str,
) -> tuple[list[str], bool, str | None]:
    """Conservatively classify OpenAI models for research workflows.

    The OpenAI model-list endpoint provides basic model metadata,
    not a complete capability matrix. Only explicitly approved
    model families are selectable for research execution.
    """

    normalized_id = model_id.casefold()

    # Embedding models.
    if "embedding" in normalized_id:
        return (
            ["embeddings"],
            False,
            "Embedding models cannot execute research workflows.",
        )

    # Audio transcription models must be checked before GPT family
    # matching because some use the gpt-4o prefix.
    if (
        "transcribe" in normalized_id
        or normalized_id.startswith(("whisper-", "gpt-transcribe"))
    ):
        return (
            ["audio_transcription"],
            False,
            "This model is specialized for audio transcription.",
        )

    # Text-to-speech and audio generation.
    if (
        normalized_id.startswith("tts-")
        or "-tts" in normalized_id
        or normalized_id.startswith("gpt-audio")
    ):
        return (
            ["audio_generation"],
            False,
            "This model is specialized for audio generation.",
        )

    # Realtime and live audio models.
    if "realtime" in normalized_id or normalized_id.startswith("gpt-live"):
        return (
            ["realtime_audio"],
            False,
            "This model is specialized for realtime audio workflows.",
        )

    # Image generation.
    if normalized_id.startswith(("dall-e", "gpt-image")):
        return (
            ["image_generation"],
            False,
            "This model is specialized for image generation.",
        )

    # Moderation.
    if "moderation" in normalized_id:
        return (
            ["moderation"],
            False,
            "This is a moderation model.",
        )

    # Coding-specialized models are not automatically approved
    # for the market research workflow.
    if "codex" in normalized_id:
        return (
            ["coding"],
            False,
            "Coding-specialized model; research compatibility is unverified.",
        )

    # Explicit allowlist for model families approved for the current
    # ChatOpenAI structured research workflow.
    research_models = {
        "gpt-4o": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-4o-mini": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-4.1": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-4.1-mini": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-4.1-nano": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5-mini": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5-nano": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.1": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.2": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.4": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.4-mini": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.4-nano": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "gpt-5.5": [
            "text_generation",
            "tool_calling",
            "vision",
        ],
        "o3": [
            "text_generation",
            "tool_calling",
        ],
    }

    # Permit dated snapshots of explicitly approved base models.
    import re

    snapshot_match = re.fullmatch(
        r"(.+)-\d{4}-\d{2}-\d{2}",
        normalized_id,
    )

    base_model_id = (
        snapshot_match.group(1)
        if snapshot_match
        else normalized_id
    )

    capabilities = research_models.get(base_model_id)

    if capabilities is not None:
        return capabilities, True, None

    return (
        [],
        False,
        "Model capabilities have not been verified for this application's structured research workflow.",
    )


async def _load_openai_models(
    client: httpx.AsyncClient,
    settings: Settings,
) -> ProviderCatalogue:
    """Retrieve models available through the configured OpenAI account."""

    api_key = _secret_value(settings.openai_api_key)

    if api_key is None:
        return _failure(
            "openai",
            configured=False,
            message="OPENAI_API_KEY is not configured.",
        )

    try:
        payload = await _fetch_json(
            client,
            OPENAI_MODELS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
        )

        raw_models = payload.get("data", [])

        if not isinstance(raw_models, list):
            raise ValueError("OpenAI returned an invalid model list.")

        models = []

        for item in raw_models:
            if not isinstance(item, dict):
                continue

            model_id = item.get("id")

            if not isinstance(model_id, str) or not model_id.strip():
                continue

            capabilities, supports_research, disabled_reason = (
                _classify_openai_model(model_id)
            )

            shutdown_date = item.get("shutdown_date")

            is_active = not (
                isinstance(shutdown_date, str)
                and shutdown_date < date.today().isoformat()
            )

            if not is_active:
                supports_research = False
                disabled_reason = "This model has reached its shutdown date."

            models.append(
                ProviderModel(
                    provider="openai",
                    model_id=model_id,
                    display_name=model_id,
                    owned_by=item.get("owned_by"),
                    capabilities=capabilities,
                    supports_research=supports_research and is_active,
                    disabled_reason=disabled_reason,
                    available=is_active,
                )
            )

        models.sort(
            key=lambda model: (
                not model.supports_research,
                model.display_name.casefold(),
            )
        )

        return ProviderCatalogue(
            provider="openai",
            configured=True,
            available=True,
            models=models,
        )

    except Exception:
        logger.exception("Unable to retrieve the OpenAI model catalogue.")

        return _failure(
            "openai",
            configured=True,
            message="Unable to retrieve models from OpenAI.",
        )


async def get_model_catalogue(
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ModelCatalogueResponse:
    """Discover available models across all configured providers."""

    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    ) as client:
        groq, ollama, openai = await asyncio.gather(
            _load_groq_models(client, settings),
            _load_ollama_models(client, settings),
            _load_openai_models(client, settings),
        )

    return ModelCatalogueResponse(
        default_provider=settings.supervisor_llm_provider,
        default_model=settings.supervisor_llm_model,
        providers=[
            groq,
            ollama,
            openai,
        ],
    )


async def get_provider_catalogue(
    settings: Settings,
    provider: ProviderName,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> ProviderCatalogue:
    """Discover models from only the requested provider."""

    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    ) as client:
        if provider == "groq":
            return await _load_groq_models(client, settings)

        if provider == "ollama":
            return await _load_ollama_models(client, settings)

        if provider == "openai":
            return await _load_openai_models(client, settings)

    raise ValueError(f"Unsupported model provider: {provider}")
