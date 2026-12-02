from __future__ import annotations

import pytest

from market_intelligence.cache.scoped_tools import (
    ScopedToolCache,
    build_scoped_tool_cache_key,
)


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expiries = {}
        self.fail_get = False
        self.fail_set = False

    async def get(self, key):
        if self.fail_get:
            raise ConnectionError("redis unavailable")
        return self.values.get(key)

    async def set(self, key, value, ex):
        if self.fail_set:
            raise ConnectionError("redis unavailable")
        self.values[key] = value
        self.expiries[key] = ex


class FakeTool:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    async def ainvoke(self, arguments):
        self.calls += 1
        return {"result": self.result, "arguments": arguments}


def test_cache_key_isolated_by_tenant_dataset_tool_and_arguments():
    common = {
        "user_id": "user-a",
        "dataset_id": "dataset-a",
        "tool_name": "analytics__get_sales_summary",
        "arguments": {"start_date": "2025-01-01"},
    }
    base_key = build_scoped_tool_cache_key(**common)
    assert base_key != build_scoped_tool_cache_key(**{**common, "user_id": "user-b"})
    assert base_key != build_scoped_tool_cache_key(**{**common, "dataset_id": "dataset-b"})
    assert base_key != build_scoped_tool_cache_key(**{**common, "tool_name": "analytics__get_top_products"})
    assert base_key != build_scoped_tool_cache_key(**{**common, "arguments": {"start_date": "2025-02-01"}})



@pytest.mark.asyncio
async def test_cache_hits_and_uses_tool_specific_expiry():
    redis = FakeRedis()
    tool = FakeTool([{"total": 12}])
    cache = ScopedToolCache(redis, user_id="user-a", dataset_id="dataset-a")
    first = await cache.invoke("analytics__get_sales_summary", tool, {"month": 1})
    second = await cache.invoke("analytics__get_sales_summary", tool, {"month": 1})
    assert first == second
    assert tool.calls == 1
    assert set(redis.expiries.values()) == {300}


@pytest.mark.asyncio
async def test_cache_bypassed_without_user_scope_or_for_unknown_tool():
    redis = FakeRedis()
    tool = FakeTool({"ok": True})
    unscoped = ScopedToolCache(redis, user_id=None, dataset_id=None)
    await unscoped.invoke("analytics__get_sales_summary", tool, {})
    await unscoped.invoke("other__not_cacheable", tool, {})
    assert tool.calls == 2
    assert redis.values == {}


@pytest.mark.asyncio
async def test_redis_failures_do_not_block_tool_execution():
    redis = FakeRedis()
    redis.fail_get = True
    redis.fail_set = True
    tool = FakeTool({"ok": True})
    cache = ScopedToolCache(redis, user_id="user-a", dataset_id=None)
    result = await cache.invoke("research__get_fred_series_observations", tool, {"series_id": "GDP"})
    assert result["result"] == {"ok": True}
    assert tool.calls == 1


@pytest.mark.asyncio
async def test_news_cache_has_short_ttl():
    redis = FakeRedis()
    tool = FakeTool({"articles": []})
    cache = ScopedToolCache(redis, user_id="user-a", dataset_id=None)
    await cache.invoke("research__search_market_news", tool, {"query": "rates"})
    assert set(redis.expiries.values()) == {90}


@pytest.mark.asyncio
async def test_same_prompt_from_two_users_does_not_share_cached_result():
    redis = FakeRedis()
    tool = FakeTool({"tenant": "fresh"})
    cache_a = ScopedToolCache(redis, user_id="user-a", dataset_id="dataset-a")
    cache_b = ScopedToolCache(redis, user_id="user-b", dataset_id="dataset-a")

    await cache_a.invoke("analytics__get_sales_summary", tool, {"month": 1})
    await cache_b.invoke("analytics__get_sales_summary", tool, {"month": 1})

    assert tool.calls == 2
    assert len(redis.values) == 2
