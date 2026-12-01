"""Tenant-scoped Redis response caching for deterministic MCP tool calls."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Mapping
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TOOL_TTLS = {
    "analytics__": 300,
    "research__get_fred_series_observations": 900,
    "research__search_market_news": 90,
}


def build_scoped_tool_cache_key(
    *,
    user_id: str,
    dataset_id: str | None,
    tool_name: str,
    arguments: Mapping[str, Any],
) -> str:
    """Hash all inputs that affect a tool response, including tenant ownership."""

    if not user_id.strip():
        raise ValueError("A user ID is required for scoped tool caching.")
    canonical = json.dumps(
        {
            "user_id": user_id,
            "dataset_id": dataset_id or "builtin",
            "tool_name": tool_name,
            "arguments": arguments,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"mi:tool-cache:v1:{digest}"


class ScopedToolCache:
    """Best-effort Redis cache whose keys are isolated by user and dataset."""

    def __init__(
        self,
        redis_client: Any | None,
        *,
        user_id: str | None,
        dataset_id: str | None,
    ) -> None:
        self.redis = redis_client
        self.user_id = user_id
        self.dataset_id = dataset_id

    def _ttl(self, tool_name: str) -> int | None:
        if tool_name.startswith("analytics__"):
            return DEFAULT_TOOL_TTLS["analytics__"]
        for prefix, ttl in DEFAULT_TOOL_TTLS.items():
            if tool_name.startswith(prefix):
                return ttl
        return None

    async def invoke(self, tool_name: str, tool: Any, arguments: Mapping[str, Any]) -> Any:
        """Return a cached JSON-safe tool result or execute the tool once."""

        ttl = self._ttl(tool_name)
        if self.redis is None or self.user_id is None or ttl is None:
            return await tool.ainvoke(dict(arguments))

        key = build_scoped_tool_cache_key(
            user_id=self.user_id,
            dataset_id=self.dataset_id,
            tool_name=tool_name,
            arguments=arguments,
        )
        try:
            cached = await self.redis.get(key)
            if cached is not None:
                if isinstance(cached, bytes):
                    cached = cached.decode("utf-8")
                return json.loads(cached)
        except Exception as exc:  # Cache availability must never block research.
            logger.warning("Scoped MCP cache read failed (%s).", type(exc).__name__)

        result = await tool.ainvoke(dict(arguments))
        try:
            encoded = json.dumps(result, ensure_ascii=False, default=str)
            await self.redis.set(key, encoded, ex=ttl)
        except Exception as exc:  # Research result remains valid without caching.
            logger.warning("Scoped MCP cache write failed (%s).", type(exc).__name__)
        return result
