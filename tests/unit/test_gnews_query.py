import pytest

from market_intelligence.mcp.external_research import server
from market_intelligence.mcp.external_research.server import normalize_gnews_query


def test_quotes_hyphenated_year_range():
    assert normalize_gnews_query(
        "retail market trends consumer spending patterns 2011-2012"
    ) == (
        'retail market trends consumer spending patterns "2011-2012"'
    )


def test_preserves_boolean_operators():
    assert normalize_gnews_query(
        'retail OR "consumer spending"'
    ) == 'retail OR "consumer spending"'


def test_quotes_punctuation_bearing_terms():
    assert normalize_gnews_query(
        "retail, GDP."
    ) == '"retail," "GDP."'


def test_rejects_unmatched_quotes():
    with pytest.raises(ValueError, match="unmatched"):
        normalize_gnews_query('"retail market')


@pytest.mark.parametrize("query", [None, "None", "null", "undefined", "N/A"])
def test_rejects_null_or_missing_gnews_queries(query):
    with pytest.raises(ValueError, match="GNews query"):
        normalize_gnews_query(query)


async def test_gnews_http_429_retries_with_bounded_backoff(monkeypatch):
    import httpx

    request = httpx.Request("GET", "https://example.test/search")
    responses = [
        httpx.Response(
            429,
            request=request,
            headers={"Retry-After": "1"},
            json={"message": "Too many requests."},
        ),
        httpx.Response(200, request=request, json={"articles": []}),
    ]

    class FakeClient:
        calls = 0

        async def get(self, url, params):
            self.calls += 1
            return responses.pop(0)

    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(server.asyncio, "sleep", fake_sleep)

    client = FakeClient()
    result = await server.fetch_json(
        client,
        "GNews",
        "https://example.test/search",
        {"q": "retail trends"},
    )

    assert result == {"articles": []}
    assert client.calls == 2
    assert delays == [1.0]
