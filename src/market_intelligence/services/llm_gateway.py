"""Unified, policy-controlled LangChain model gateway.

The gateway owns provider construction, request budgets, correlation metadata,
usage logging, and optional routing through a self-hosted Portkey gateway.
Provider credentials are supplied by the authenticated user's effective
Settings object (resolved by the worker), never from a shared cloud key when
per-user key enforcement is active.
"""

from __future__ import annotations

import hashlib
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Any, Literal

from market_intelligence.core.config import Settings

try:
    from langchain_ollama import ChatOllama
except ImportError:  # pragma: no cover - dependency is required by the runtime
    ChatOllama = None  # type: ignore[assignment,misc]

logger = logging.getLogger(__name__)
Provider = Literal["ollama", "groq", "openai"]

_llm_context: ContextVar[dict[str, str] | None] = ContextVar(
    "mi_llm_context", default=None
)


@contextmanager
def llm_execution_context(
    *,
    job_id: str,
    user_id: str | None = None,
    task_mode: str = "research",
    conversation_id: str | None = None,
):
    """Attach non-sensitive identifiers to all LLM calls in this async scope."""

    context = {"job_id": str(job_id), "task_mode": task_mode}
    if user_id:
        context["user_ref"] = hashlib.sha256(str(user_id).encode()).hexdigest()[:16]
    if conversation_id:
        context["conversation_id"] = str(conversation_id)
    token: Token[dict[str, str] | None] = _llm_context.set(context)
    try:
        yield
    finally:
        _llm_context.reset(token)


def build_llm_run_config(provider: str, model: str | None = None) -> dict[str, Any]:
    """Build LangSmith-compatible tags and metadata without prompt contents."""

    metadata: dict[str, Any] = {"provider": provider}
    if model:
        metadata["model"] = model
    metadata.update(_llm_context.get() or {})
    return {
        "tags": ["async-market-intelligence", f"provider:{provider}"],
        "metadata": metadata,
    }


def configure_langsmith(settings: Settings) -> None:
    """Export the configured LangSmith settings for LangChain auto-tracing."""

    if not settings.langsmith_tracing:
        return
    if (
        settings.langsmith_api_key is None
        or not settings.langsmith_api_key.get_secret_value().strip()
    ):
        logger.warning("LangSmith tracing was enabled but LANGSMITH_API_KEY is missing.")
        return

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project


def _usage_callback() -> Any:
    """Create a callback that records token counts without logging prompt data."""

    try:
        from langchain_core.callbacks import BaseCallbackHandler
    except ImportError:  # pragma: no cover - dependency is part of the runtime
        return None

    class UsageLoggingCallback(BaseCallbackHandler):
        def on_llm_end(self, response: Any, **kwargs: Any) -> None:
            usage: dict[str, Any] = {}
            llm_output = getattr(response, "llm_output", None) or {}
            if isinstance(llm_output, dict):
                usage = llm_output.get("token_usage") or llm_output.get("usage") or {}
            if not usage:
                generations = getattr(response, "generations", []) or []
                for generation_group in generations:
                    for generation in generation_group:
                        message_usage = getattr(
                            getattr(generation, "message", None), "usage_metadata", None
                        )
                        if message_usage:
                            usage = message_usage
                            break
                    if usage:
                        break
            context = _llm_context.get() or {}
            logger.info(
                "llm.completed job_id=%s provider_run=%s usage=%s",
                context.get("job_id", "n/a"),
                kwargs.get("run_id", "n/a"),
                usage or "unavailable",
            )

        def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
            context = _llm_context.get() or {}
            logger.warning(
                "llm.failed job_id=%s error_type=%s",
                context.get("job_id", "n/a"),
                type(error).__name__,
            )

    return UsageLoggingCallback()


def _provider_api_key(settings: Settings, provider: Provider) -> str | None:
    if provider == "ollama":
        return None
    secret = settings.groq_api_key if provider == "groq" else settings.openai_api_key
    value = secret.get_secret_value().strip() if secret is not None else ""
    if not value:
        raise ValueError(f"{provider.upper()}_API_KEY is not configured for this request.")
    return value


def create_chat_model(
    settings: Settings,
    *,
    provider: Provider,
    model: str,
    temperature: float = 0.0,
    max_completion_tokens: int | None = None,
    context_length: int | None = None,
    reasoning: bool | str | None = None,
) -> Any:
    """Create a provider client with common timeouts and observability hooks.

    Bounded transient retries are applied by ``invoke_structured_output`` so
    the retry behavior is shared across the Ollama and cloud adapters.
    """

    if max_completion_tokens is not None and max_completion_tokens < 1:
        raise ValueError("max_completion_tokens must be positive.")
    if context_length is not None and context_length < 2048:
        raise ValueError("context_length must be at least 2048 tokens.")
    if temperature < 0:
        raise ValueError("temperature cannot be negative.")
    if not model or not model.strip():
        raise ValueError("A model identifier is required.")

    callback = _usage_callback()
    callbacks = [callback] if callback is not None else []
    common = {
        "temperature": temperature,
        "timeout": getattr(settings, "llm_request_timeout_seconds", 120),
        "callbacks": callbacks,
        # All provider retries are governed by the shared structured-output
        # policy; do not stack SDK retries underneath it.
        "max_retries": 0,
    }

    if provider == "ollama":
        ollama_class = ChatOllama
        if ollama_class is None:
            from langchain_ollama import ChatOllama as ollama_class

        timeout_seconds = getattr(settings, "llm_request_timeout_seconds", 120)
        # ``num_predict`` limits generated tokens; ``num_ctx`` reserves the
        # combined prompt + image + generated-output context. They are not
        # interchangeable. Only pass num_ctx when a caller explicitly sets it
        # so all existing Ollama workloads retain their configured defaults.
        ollama_options: dict[str, Any] = {
            "model": model,
            "base_url": settings.ollama_base_url.rstrip("/"),
            "num_predict": max_completion_tokens,
            "reasoning": reasoning,
            "client_kwargs": {"timeout": timeout_seconds},
            "callbacks": callbacks,
            "temperature": temperature,
        }
        if context_length is not None:
            ollama_options["num_ctx"] = context_length
        return ollama_class(**ollama_options)

    api_key = _provider_api_key(settings, provider)

    if settings.portkey_enabled:
        from urllib.parse import urlparse

        from langchain_openai import ChatOpenAI

        parsed = urlparse(settings.portkey_base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("PORTKEY_BASE_URL must be an absolute HTTP(S) URL.")
        if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("An HTTP Portkey URL is allowed only for a local gateway.")
        headers = {"x-portkey-provider": provider}
        if settings.portkey_config_id:
            headers["x-portkey-config"] = settings.portkey_config_id
        return ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=settings.portkey_base_url.rstrip("/"),
            default_headers=headers,
            max_tokens=max_completion_tokens,
            **common,
        )

    if provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=model,
            api_key=api_key,
            max_tokens=max_completion_tokens,
            **common,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        max_tokens=max_completion_tokens,
        **common,
    )
