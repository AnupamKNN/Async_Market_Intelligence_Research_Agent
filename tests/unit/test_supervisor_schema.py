import pytest

from market_intelligence.core.config import Settings
from market_intelligence.orchestration import supervisor as supervisor_module
from market_intelligence.orchestration.supervisor import normalize_news_query
from market_intelligence.schemas.supervisor import SupervisorPlan


def test_fred_target_adds_external_source_to_candidate_plan():
    plan = SupervisorPlan(
        sources=["internal"],
        fred_series_ids=["UNRATE"],
        analysis_objectives=["Analyze historical retail sales performance."],
    )

    assert plan.sources == ["internal", "external"]


def test_news_target_adds_external_source_to_candidate_plan():
    plan = SupervisorPlan(
        sources=["internal"],
        news_query="UK retail market developments",
        analysis_objectives=["Assess relevant market developments."],
    )

    assert plan.sources == ["internal", "external"]


def test_external_target_infers_source_when_sources_are_omitted():
    plan = SupervisorPlan(
        fred_series_ids=["CPIAUCSL"],
        analysis_objectives=["Compare inflation with retail trends."],
    )

    assert plan.sources == ["external"]


def test_external_source_without_retrieval_target_is_rejected():
    with pytest.raises(
        ValueError,
        match="External research requires FRED series IDs or a news query",
    ):
        SupervisorPlan(
            sources=["external"],
            analysis_objectives=["Review current market developments."],
        )


def test_duplicate_sources_are_rejected():
    with pytest.raises(ValueError, match="Research sources must be unique"):
        SupervisorPlan(
            sources=["internal", "internal"],
            analysis_objectives=["Analyze internal retail performance."],
        )


async def test_explicit_internal_selection_overrides_inferred_external_source(
    monkeypatch,
):
    settings = Settings.model_construct(
        supervisor_llm_provider="ollama",
        supervisor_llm_model="qwen3.5:9b",
        supervisor_llm_temperature=0.0,
    )

    # The candidate plan contains an external target. The schema correctly
    # infers external, but the user's explicit internal-only choice wins.
    candidate_plan = SupervisorPlan(
        sources=["internal"],
        fred_series_ids=["UNRATE"],
        analysis_objectives=["Analyze historical retail sales performance."],
        rationale="Analyze the supplied retail dataset.",
    )

    assert candidate_plan.sources == ["internal", "external"]

    class FakeStructuredModel:
        async def ainvoke(self, messages):
            return candidate_plan.model_dump(mode="json")

    class FakeChatModel:
        def with_structured_output(self, schema, **kwargs):
            assert schema is SupervisorPlan
            assert kwargs["method"] == "function_calling"
            assert kwargs["include_raw"] is True
            return FakeStructuredModel()

    monkeypatch.setattr(
        supervisor_module,
        "create_chat_model",
        lambda *args, **kwargs: FakeChatModel(),
    )

    node = supervisor_module.create_supervisor_node(settings)

    result = await node(
        {
            "question": "Analyze the historical retail dataset.",
            "requested_sources": ["internal"],
        }
    )

    assert result["retrieval_mode"] == "internal_only"
    assert result["include_internal"] is True
    assert result["include_external"] is False
    assert result["planned_fred_series"] == []
    assert result["planned_news_query"] is None
    assert result["supervisor_decision"]["sources"] == ["internal"]


@pytest.mark.parametrize(
    "value",
    [None, "", "None", "null", "undefined", "N/A", "na"],
)
def test_normalize_news_query_rejects_null_placeholders(value):
    assert normalize_news_query(value) is None


def test_normalize_news_query_keeps_valid_search_text():
    assert normalize_news_query("  retail   industry developments  ") == (
        "retail industry developments"
    )


async def test_dashboard_reference_request_forces_internal_research_without_external_intent(
    monkeypatch,
):
    settings = Settings.model_construct(
        supervisor_llm_provider="ollama",
        supervisor_llm_model="qwen3.5:9b",
        supervisor_llm_temperature=0.0,
    )

    candidate_payload = {
        "sources": ["internal", "external"],
        "fred_series_ids": [],
        "news_query": "None",
        "analysis_objectives": [
            "Generate a dashboard overview from the uploaded retail dataset."
        ],
        "rationale": "Use the uploaded dataset and visual reference.",
    }

    class FakeStructuredModel:
        async def ainvoke(self, messages):
            return candidate_payload

    class FakeChatModel:
        def with_structured_output(self, schema, **kwargs):
            return FakeStructuredModel()

    monkeypatch.setattr(
        supervisor_module,
        "create_chat_model",
        lambda *args, **kwargs: FakeChatModel(),
    )

    node = supervisor_module.create_supervisor_node(settings)
    result = await node(
        {"question": "Use this image as a reference and generate a dashboard for me."}
    )

    assert result["retrieval_mode"] == "internal_only"
    assert result["include_internal"] is True
    assert result["include_external"] is False
    assert result["include_news"] is False
    assert result["planned_fred_series"] == []
    assert result["planned_news_query"] is None


async def test_dashboard_with_explicit_external_intent_keeps_external_research(
    monkeypatch,
):
    settings = Settings.model_construct(
        supervisor_llm_provider="ollama",
        supervisor_llm_model="qwen3.5:9b",
        supervisor_llm_temperature=0.0,
    )

    candidate_payload = {
        "sources": ["internal", "external"],
        "fred_series_ids": ["CPIAUCSL"],
        "news_query": "current retail market news",
        "analysis_objectives": [
            "Compare internal retail performance with current inflation and market news."
        ],
        "rationale": "Combine transaction analysis with external context.",
    }

    class FakeStructuredModel:
        async def ainvoke(self, messages):
            return candidate_payload

    class FakeChatModel:
        def with_structured_output(self, schema, **kwargs):
            return FakeStructuredModel()

    monkeypatch.setattr(
        supervisor_module,
        "create_chat_model",
        lambda *args, **kwargs: FakeChatModel(),
    )

    node = supervisor_module.create_supervisor_node(settings)
    result = await node(
        {
            "question": (
                "Generate a dashboard comparing retail sales with current inflation "
                "and recent market news."
            )
        }
    )

    assert result["retrieval_mode"] == "mixed"
    assert result["include_external"] is True
    assert result["include_news"] is True
    assert result["planned_news_query"] == "current retail market news"


def test_explicit_dashboard_task_mode_is_dashboard_only_without_dashboard_keyword():
    assert supervisor_module._is_dashboard_only_request(
        "Build an overview from the selected dataset using this visual reference.",
        "dashboard",
    )


def test_explicit_external_intent_overrides_dashboard_only_mode():
    assert not supervisor_module._is_dashboard_only_request(
        "Build a dashboard comparing dataset sales with current inflation and market news.",
        "dashboard",
    )
