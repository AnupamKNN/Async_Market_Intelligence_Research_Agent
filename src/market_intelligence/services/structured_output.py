"""Provider-independent structured output invocation and normalization."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel


class StructuredOutputError(ValueError):
    """Raised when a provider response cannot be normalized to a JSON object."""


def _parse_object(value: object, provider: str) -> dict[str, Any]:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="python")

    if isinstance(value, Mapping):
        return dict(value)

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(
                f"{provider} returned malformed JSON structured output."
            ) from exc

        if isinstance(parsed, dict):
            return parsed

        raise StructuredOutputError(
            f"{provider} structured output must be a JSON object."
        )

    raise StructuredOutputError(
        f"{provider} returned an unsupported structured-output type: "
        f"{type(value).__name__}."
    )


def _tool_arguments(message: object) -> list[object]:
    candidates: list[object] = []

    for call in getattr(message, "tool_calls", None) or []:
        if isinstance(call, Mapping) and call.get("args") is not None:
            candidates.append(call["args"])

    additional = getattr(message, "additional_kwargs", {}) or {}

    for call in additional.get("tool_calls", []) or []:
        if isinstance(call, Mapping):
            function = call.get("function", {})
            if isinstance(function, Mapping):
                arguments = function.get("arguments")
                if arguments is not None:
                    candidates.append(arguments)

    function_call = additional.get("function_call")
    if isinstance(function_call, Mapping):
        arguments = function_call.get("arguments")
        if arguments is not None:
            candidates.append(arguments)

    return candidates


def normalize_structured_response(
    response: object,
    provider: str,
) -> dict[str, Any]:
    """Normalize provider response wrappers and messages to a JSON dictionary."""

    if isinstance(response, Mapping):
        if any(key in response for key in ("parsed", "raw", "parsing_error")):
            parsed = response.get("parsed")
            if parsed is not None:
                return _parse_object(parsed, provider)

            raw = response.get("raw")
            parsing_error = response.get("parsing_error")

            if raw is not None:
                try:
                    return normalize_structured_response(raw, provider)
                except StructuredOutputError as exc:
                    if parsing_error is not None:
                        raise StructuredOutputError(
                            f"{provider} structured output could not be normalized."
                        ) from parsing_error
                    raise exc

            if parsing_error is not None:
                raise StructuredOutputError(
                    f"{provider} structured-output parsing failed."
                ) from parsing_error

            raise StructuredOutputError(
                f"{provider} returned no parsed or raw structured output."
            )

        return _parse_object(response, provider)

    for arguments in _tool_arguments(response):
        try:
            return _parse_object(arguments, provider)
        except StructuredOutputError:
            continue

    content = getattr(response, "content", None)

    if isinstance(content, list):
        text_parts = []
        for block in content:
            if isinstance(block, str):
                text_parts.append(block)
            elif isinstance(block, Mapping):
                structured_json = block.get("json")
                if isinstance(structured_json, Mapping):
                    return dict(structured_json)
                block_text = block.get("text")
                if isinstance(block_text, str):
                    text_parts.append(block_text)
        content = "\\n".join(text_parts)

    if isinstance(content, str) and content.strip():
        return _parse_object(content.strip(), provider)

    metadata = getattr(response, "response_metadata", {}) or {}
    finish_reason = (
        metadata.get("done_reason")
        or metadata.get("finish_reason")
        or "unknown"
    )

    raise StructuredOutputError(
        f"{provider} returned an empty structured response "
        f"(finish_reason={finish_reason})."
    )


async def invoke_structured_output(
    model: Any,
    schema: type[BaseModel],
    messages: list[Any],
    provider: str,
    *,
    method: str = "function_calling",
    strict: bool = False,
    ollama_method: str = "json_schema",
) -> dict[str, Any]:
    """Invoke a provider adapter and return a plain dictionary.

    Ollama receives the JSON Schema through its native ``format`` binding.
    Other providers use the requested LangChain structured-output method.
    """

    json_schema = schema.model_json_schema()

    if provider == "ollama" and ollama_method == "function_calling":
        request_model = model.with_structured_output(
            schema,
            method="function_calling",
            include_raw=True,
        )
    elif provider == "ollama":
        request_model = model.bind(format=json_schema)
    elif method == "json_schema":
        request_model = model.with_structured_output(
            schema,
            method="json_schema",
            strict=strict,
            include_raw=True,
        )
    else:
        request_model = model.with_structured_output(
            json_schema,
            method=method,
            include_raw=True,
        )

    response = await request_model.ainvoke(messages)
    return normalize_structured_response(response, provider)
