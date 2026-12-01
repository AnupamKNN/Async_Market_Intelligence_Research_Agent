"""Execution tests for the compiled market research graph."""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest
from langchain_core.tools import StructuredTool

from market_intelligence.core.config import Settings
from market_intelligence.orchestration import (
    analyst as analyst_module,
)
from market_intelligence.orchestration import (
    collector as collector_module,
)
from market_intelligence.orchestration import (
    graph as graph_module,
)
from market_intelligence.orchestration import (
    supervisor as supervisor_module,
)
from market_intelligence.orchestration.graph import build_research_graph
from market_intelligence.schemas.analyst import AnalystFindings
from market_intelligence.schemas.collector import CollectorObjectiveResponse
from market_intelligence.schemas.supervisor import SupervisorPlan
from market_intelligence.services.dataset_analytics_context import (
    UploadedDatasetContext,
)

TEST_RESEARCH_OBJECTIVES = [
    (
        "Summarize overall retail purchasing patterns in the UCI "
        "Online Retail dataset."
    ),
    (
        "Identify top-selling products and categories to characterize "
        "customer purchasing behavior."
    ),
    (
        "Examine customer-level purchasing patterns such as repeat "
        "purchases and order frequency."
    ),
    (
        "Compare internal retail sales trends with external "
        "macroeconomic and market conditions during the dataset period."
    ),
    (
        "Assess how external economic indicators and market news "
        "may have influenced observed retail purchasing patterns."
    ),
]


class FakeResearchStructuredModel:
    """Deterministic structured-output model for graph execution tests."""

    def __init__(self):
        self.schema = None
        self.include_raw = False

    def bind(self, **kwargs):
        self.schema = kwargs.get("format")
        self.include_raw = False
        return self

    def with_structured_output(self, schema, **kwargs):
        self.schema = schema
        self.include_raw = kwargs.get("include_raw", False)
        return self

    def _matches_schema(self, schema_type):
        return self.schema is schema_type or (
            isinstance(self.schema, dict)
            and self.schema.get("title") == schema_type.__name__
        )

    def _format_response(self, payload):
        if hasattr(payload, "model_dump"):
            payload = payload.model_dump(mode="json")

        if self.include_raw:
            return {
                "raw": None,
                "parsed": payload,
                "parsing_error": None,
            }

        return payload

    async def ainvoke(self, messages):
        """Return deterministic responses matching each agent schema."""

        is_supervisor_schema = (
            self.schema is SupervisorPlan
            or (
                isinstance(self.schema, dict)
                and self.schema.get("title") == "SupervisorPlan"
            )
        )

        if is_supervisor_schema:
            payload = SupervisorPlan(
                sources=["internal", "external"],
                fred_series_ids=["RSAFS"],
                news_query="retail purchasing patterns",
                analysis_objectives=TEST_RESEARCH_OBJECTIVES,
                rationale="Deterministic research plan for testing.",
            ).model_dump(mode="json")

            if self.include_raw:
                return {
                    "raw": None,
                    "parsed": payload,
                    "parsing_error": None,
                }

            return payload

        content = messages[-1].content

        if self._matches_schema(CollectorObjectiveResponse):
            start_marker = "Original objective:\n"
            end_marker = "\n\nRetrieved objective-specific evidence:"

            if start_marker not in content or end_marker not in content:
                raise AssertionError(
                    "Collector prompt does not match the expected structure."
                )

            objective_json = content.split(start_marker, 1)[1].split(
                end_marker,
                1,
            )[0]

            objective = json.loads(objective_json)

            return self._format_response(
                CollectorObjectiveResponse(
                    objective=objective,
                    status="unsupported",
                    evidence_ids=[],
                    explanation=(
                        "The deterministic test model does not make "
                        "unsupported factual claims."
                    ),
                )
            )

        if self._matches_schema(AnalystFindings):
            payload = json.loads(content)

            findings = []

            for task in payload["objective_tasks"]:
                allowed_statuses = task["allowed_analyst_statuses"]

                status = (
                    "unsupported"
                    if "unsupported" in allowed_statuses
                    else allowed_statuses[0]
                )

                findings.append(
                    {
                        "objective": task["objective_id"],
                        "status": status,
                        "finding": (
                            "The available evidence does not establish "
                            "this objective."
                        ),
                        "supporting_fields": [],
                        "business_implication": (
                            "No specific business implication can be "
                            "established from the available evidence."
                        ),
                        "limitation": (
                            "The conclusion is limited by the available "
                            "evidence and source coverage."
                        ),
                    }
                )

            return self._format_response(
                AnalystFindings.model_validate(
                    {
                        "executive_summary": (
                            "The analysis was evaluated using the available "
                            "evidence and source coverage."
                        ),
                        "findings": findings,
                        "recommendations": [],
                        "limitations": [],
                        "confidence": "low",
                    }
                )
            )

        raise AssertionError(
            f"Unexpected structured-output schema: {self.schema}"
        )


@pytest.fixture(autouse=True)
def isolate_research_graph_llms(monkeypatch):
    """Prevent research graph tests from making external LLM requests."""

    def fake_create_chat_model(settings, **kwargs):
        return FakeResearchStructuredModel()

    monkeypatch.setattr(
        supervisor_module,
        "create_chat_model",
        fake_create_chat_model,
    )

    monkeypatch.setattr(
        collector_module,
        "create_chat_model",
        fake_create_chat_model,
    )

    monkeypatch.setattr(
        analyst_module,
        "create_chat_model",
        fake_create_chat_model,
    )

def build_mock_tools(news_responses=None, news_queries=None):
    calls_started = set()
    both_started = asyncio.Event()
    pending_news_responses = list(news_responses or [])
    captured_news_queries = news_queries if news_queries is not None else []

    async def wait_for_parallel_peer(name: str) -> None:
        calls_started.add(name)

        if len(calls_started) == 3:
            both_started.set()

        await asyncio.wait_for(both_started.wait(), timeout=2)

    async def database_health():
        return {"status": "healthy"}

    async def dataset_overview():
        return {
            "total_records": 1044848,
            "unique_invoices": 53628,
            "unique_products": 5304,
            "unique_customers": 5942,
            "unique_countries": 43,
            "first_transaction": "2009-12-01",
            "last_transaction": "2011-12-09",
        }

    async def sales_summary(start_date: str, end_date: str):
        await wait_for_parallel_peer("sales")
        return {
            "positive_line_value": "1000.00",
            "negative_adjustment_value": "-100.00",
            "net_line_value": "900.00",
            "transaction_lines": 100,
        }

    async def top_products(limit: int, start_date: str, end_date: str):
        await wait_for_parallel_peer("products")
        return [
            {
                "stock_code": "22423",
                "description": "Product A",
                "net_line_value": "100.00",
                "positive_line_value": "100.00",
                "negative_adjustment_value": "0.00",
                "total_positive_line_value": "1000.00",
                "positive_line_value_share_pct": "10.00",
            }
        ][:limit]

    async def monthly_sales_analysis(start_date: str, end_date: str):
        await wait_for_parallel_peer("monthly")
        return {
            "start_date": start_date,
            "end_date": end_date,
            "monthly_trend": [
                {
                    "month": "2011-01",
                    "month_label": "Jan 2011",
                    "net_line_value": "900.00",
                    "mom_change_pct": "10.00",
                    "yoy_change_pct": "20.00",
                    "is_complete_month": True,
                }
            ],
            "seasonality": [
                {
                    "calendar_month": "January",
                    "average_net_line_value": "900.00",
                    "seasonal_index_pct": "100.00",
                    "months_observed": 2,
                }
            ],
            "anomaly_analysis": {
                "status": "evaluated",
                "method": "modified_z_score_mad",
                "months_evaluated": 12,
                "anomalies": [],
                "note": "No outliers detected.",
            },
            "limitations": [],
        }

    async def fred_observations(
        series_id: str,
        observation_start: str,
        observation_end: str,
        limit: int,
        sort_order: str,
        units: str,
    ):
        """Return a valid mock response matching the production FRED contract."""

        return {
            "provider": "Federal Reserve Bank of St. Louis - FRED",
            "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
            "retrieved_at_utc": "2026-11-25T10:00:00+00:00",
            "series": {
                "id": series_id,
                "title": f"Mock FRED series {series_id}",
                "frequency": "Monthly",
                "units": "Millions of Dollars",
                "seasonal_adjustment": "Seasonally Adjusted",
                "observation_start": observation_start,
                "observation_end": observation_end,
                "last_updated": "2026-11-25",
            },
            "requested_transformation": units,
            "returned_observations": 0,
            "observations": [],
        }

    async def market_news(
        query: str,
        lang: str,
        max_articles: int,
        sort_by: str,
    ):
        captured_news_queries.append(query)

        if pending_news_responses:
            response = pending_news_responses.pop(0)
            return {**response, "query": query}

        return {
            "provider": "GNews",
            "query": query,
            "retrieved_at_utc": "2026-11-10T10:00:00+00:00",
            "articles": [],
        }

    definitions = [
        ("analytics__database_health", database_health),
        ("analytics__get_dataset_overview", dataset_overview),
        ("analytics__get_sales_summary", sales_summary),
        ("analytics__get_top_products", top_products),
        ("analytics__get_monthly_sales_analysis", monthly_sales_analysis),
        ("research__get_fred_series_observations", fred_observations),
        ("research__search_market_news", market_news),
    ]

    return [
        StructuredTool.from_function(
            coroutine=function,
            name=name,
            description=f"Mock tool: {name}",
        )
        for name, function in definitions
    ], calls_started


def make_gnews_response(
    *,
    title: str,
    description: str,
    url: str,
):
    return {
        "provider": "GNews",
        "retrieved_at_utc": "2026-11-10T10:00:00+00:00",
        "total_articles_available": 1,
        "articles": [
            {
                "title": title,
                "description": description,
                "url": url,
                "published_at": "2010-06-15T09:00:00Z",
                "publisher": "Example Research Journal",
                "publisher_url": "https://example.com",
            }
        ],
    }


async def test_internal_research_graph_execution():
    tools, calls_started = build_mock_tools()
    graph = build_research_graph(
        tools,
        settings=Settings(),
    )

    result = await graph.ainvoke(
        {
            "question": ("Analyze retail sales performance and identify the top products."),
            "requested_sources": ["internal"],
            "product_limit": 5,
        }
    )

    from collections import Counter

    print("\nPLANNED NEWS QUERY:", result.get("planned_news_query"))
    print("PLANNED FRED SERIES:", result.get("planned_fred_series"))

    print(
        "EVIDENCE BY PROVIDER:",
        Counter(item.get("provider") for item in result.get("external_evidence", [])),
    )

    print(
        "RETRIEVAL DIAGNOSTICS:",
        {
            key: value
            for key, value in result.items()
            if any(term in key.lower() for term in ("error", "failure"))
        },
    )

    # Both internal analytics tools must execute concurrently.
    assert calls_started == {"sales", "products", "monthly"}

    # Retrieval results.
    assert result["retrieval_mode"] == "internal_only"
    assert result["internal_data"]["sales_summary"]["net_line_value"] == "900.00"
    assert result["internal_data"]["top_products"][0]["description"] == "Product A"

    # Deterministic reconciliation.
    assert result["quantitative_analysis"]["status"] == "validated"
    assert result["quantitative_analysis"]["reconciliation_passed"] is True
    assert result["quantitative_analysis"]["reconciliation_difference"] == "0.00"

    # Final report.
    assert result["synthesis_mode"] == "human_readable_deterministic"
    assert "Product A" in result["report"]
    assert "900.00" in result["report"]
    assert result["errors"] == []

    assert result["internal_data"]["monthly_sales_analysis"]["monthly_trend"]
    assert "How sales moved over time" in result["report"]
    assert "When sales tend to be strongest" in result["report"]
    assert "10.00%" in result["report"]


async def test_crag_retries_and_accepts_corrected_evidence():
    news_queries = []

    tools, calls_started = build_mock_tools(
        news_responses=[
            make_gnews_response(
                title="Weather outlook warns of coastal storms",
                description="Meteorologists forecast rainfall and strong winds.",
                url="https://example.com/weather-1",
            ),
            make_gnews_response(
                title="Retail purchasing patterns shift across stores",
                description=(
                    "Retail purchasing patterns reveal changing consumer buying behavior."
                ),
                url="https://example.com/retail-1",
            ),
        ],
        news_queries=news_queries,
    )

    graph = build_research_graph(
        tools,
        settings=Settings(),
    )

    result = await graph.ainvoke(
        {
            "question": "Analyze retail purchasing patterns in the dataset.",
            "requested_sources": ["internal", "external"],
            "news_query": "retail purchasing patterns",
            "product_limit": 5,
        }
    )

    # Internal retrieval remains operational.
    assert calls_started == {"sales", "products", "monthly"}
    assert result["internal_data"]["sales_summary"]["net_line_value"] == "900.00"

    # Initial retrieval plus exactly one corrective retrieval.
    assert len(news_queries) == 2
    assert news_queries[0] == "retail purchasing patterns"
    assert news_queries[1] != news_queries[0]

    # The corrected evidence is graded successfully.
    assert result["crag_attempts"] == 1
    assert result["crag_status"] == "sufficient"
    assert result["research_quality"]["comparison_candidates"] == 1

    # The initial and corrective GNews evidence are both retained.
    assert len(result["external_evidence"]) == 2

    gnews_bundles = [
        bundle
        for bundle in result["external_bundles"]
        if bundle["provider"] == "GNews"
    ]

    assert len(gnews_bundles) == 2
    assert result["errors"] == []


async def test_crag_stops_after_two_retries_and_deduplicates_evidence():
    news_queries = []

    repeated_irrelevant_article = make_gnews_response(
        title="Weather outlook warns of coastal storms",
        description="Meteorologists forecast rainfall and strong winds.",
        url="https://example.com/weather-repeated",
    )

    tools, _ = build_mock_tools(
        news_responses=[
            repeated_irrelevant_article,
            repeated_irrelevant_article,
            repeated_irrelevant_article,
        ],
        news_queries=news_queries,
    )

    graph = build_research_graph(
        tools,
        settings=Settings(),
    )

    result = await graph.ainvoke(
        {
            "question": "Analyze retail purchasing patterns in the dataset.",
            "requested_sources": ["internal", "external"],
            "news_query": "retail purchasing patterns",
            "product_limit": 5,
        }
    )

    # One initial retrieval and two corrective retrievals.
    assert len(news_queries) == 3
    assert len(set(news_queries)) == 3

    assert result["crag_attempts"] == 2
    assert result["crag_status"] == "retry_exhausted"

    # Repeated article IDs must not accumulate.
    assert len(result["external_evidence"]) == 1

    # Internal analytics still complete despite weak external evidence.
    assert result["internal_data"]["sales_summary"]["net_line_value"] == "900.00"
    assert result["quantitative_analysis"]["status"] == "validated"
    assert result["errors"] == []


async def test_uploaded_dataset_analytics_graph_execution(
    monkeypatch,
    tmp_path: Path,
):
    """Uploaded dataset analytics executes without exposing its private path."""

    dataset_path = tmp_path / "private_sales.csv"

    dataset_path.write_text(
        "Region,Sales Amount\n"
        "North | West,10.5\n"
        "South,7.25\n"
        "North | West,5.25\n",
        encoding="utf-8",
    )

    columns = (
        {
            "column_name": "Region",
            "normalized_name": "region",
            "inferred_type": "string",
            "null_count": 0,
            "distinct_count": 2,
        },
        {
            "column_name": "Sales Amount",
            "normalized_name": "sales_amount",
            "inferred_type": "number",
            "null_count": 0,
            "distinct_count": 3,
        },
    )

    dataset_context = UploadedDatasetContext(
        dataset_id=uuid4(),
        dataset_name="Private Sales Dataset",
        file_path=dataset_path,
        file_format="csv",
        row_count=3,
        column_count=2,
        columns=columns,
    )

    planner_states = []

    async def fake_supervisor(state):
        return {
            "retrieval_mode": "internal_only",
            "include_internal": True,
            "include_external": False,
            "include_news": False,
            "planned_fred_series": [],
            "planned_news_query": None,
            "planned_historical_fred_series": [],
            "planned_current_fred_series": [],
            "target_geography": None,
            "supervisor_decision": {
                "sources": ["internal"],
                "analysis_objectives": ["Analyze sales by region."],
                "rationale": "Use internal dataset analytics.",
            },
        }

    async def fake_dataset_planner(state):
        # The private file context must not be part of graph state.
        planner_states.append(dict(state))

        return {
            "uploaded_dataset_analytics_plan": {
                "group_by": ["region"],
                "aggregations": [
                    {
                        "name": "total_sales",
                        "operation": "sum",
                        "column": "sales_amount",
                    }
                ],
                "sort_by": [
                    {
                        "field": "total_sales",
                        "direction": "desc",
                    }
                ],
                "limit": 10,
                "rationale": "Compare total sales by region.",
            },
            "uploaded_dataset_analytics_status": "planned",
        }

    # Keep this test independent of external LLM APIs.
    monkeypatch.setattr(
        graph_module,
        "create_supervisor_node",
        lambda settings: fake_supervisor,
    )

    monkeypatch.setattr(
        graph_module,
        "create_collector_node",
        lambda settings: None,
    )

    monkeypatch.setattr(
        graph_module,
        "create_analyst_node",
        lambda settings: None,
    )

    monkeypatch.setattr(
        graph_module,
        "create_dataset_analytics_planner_node",
        lambda settings, context: fake_dataset_planner,
    )

    tools, calls_started = build_mock_tools()

    graph = build_research_graph(
        tools,
        settings=Settings(),
        uploaded_dataset_context=dataset_context,
    )

    result = await graph.ainvoke(
        {
            "question": "Compare total sales by region.",
            "requested_sources": ["internal"],
            "product_limit": 5,
        }
    )

    # The existing internal retrieval pipeline remains operational.
    assert calls_started == {"sales", "products", "monthly"}
    assert result["retrieval_mode"] == "internal_only"

    # The uploaded-dataset planner and executor both completed.
    assert result["uploaded_dataset_analytics_status"] == "completed"

    analytics = result["uploaded_dataset_analytics"]

    assert analytics["status"] == "completed"
    assert analytics["source_rows"] == 3
    assert analytics["matched_rows"] == 3
    assert analytics["group_count"] == 2

    assert analytics["results"] == [
        {
            "region": "North | West",
            "total_sales": "15.75",
        },
        {
            "region": "South",
            "total_sales": "7.25",
        },
    ]

    # The planner received ordinary graph state, not the private context.
    assert len(planner_states) == 1
    assert str(dataset_path) not in repr(planner_states[0])

    # The physical path and dataset identifier must not appear in graph state.
    assert str(dataset_path) not in repr(result)
    assert str(dataset_context.dataset_id) not in repr(result)

    assert "uploaded_dataset_analytics_plan" in result
    assert result["errors"] == []

    assert "Your uploaded dataset" in result["report"]
    assert "Private Sales Dataset" in result["report"]
    assert "3 source rows" in result["report"]
    assert "matched **3 rows**" in result["report"]
    assert "| North \\| West | 15.75 |" in result["report"]
    # The built-in Online Retail database is not the user's uploaded file.
    assert "1,044,848 records" not in result["report"]
    assert "53,628 invoices" not in result["report"]


async def test_dashboard_mode_bypasses_collector_and_analyst(monkeypatch):
    """Dashboard generation uses analytics and visualizations, not a research report."""

    async def fake_supervisor(state):
        decision = SupervisorPlan(
            sources=["internal"],
            analysis_objectives=["Build a dashboard from the available retail metrics."],
            rationale="Dashboard generation uses internal dataset analytics.",
        ).model_dump(mode="json")
        return {
            "retrieval_mode": "internal_only",
            "include_internal": True,
            "include_external": False,
            "include_news": False,
            "planned_fred_series": [],
            "planned_news_query": None,
            "supervisor_decision": decision,
        }

    async def fail_if_called(state):
        raise AssertionError("Research-only agent must not run for dashboard tasks.")

    monkeypatch.setattr(graph_module, "create_supervisor_node", lambda settings: fake_supervisor)
    monkeypatch.setattr(graph_module, "create_collector_node", lambda settings: fail_if_called)
    monkeypatch.setattr(graph_module, "create_analyst_node", lambda settings: fail_if_called)

    tools, calls_started = build_mock_tools()
    graph = build_research_graph(tools, settings=Settings())

    result = await graph.ainvoke(
        {
            "question": "Use this image as a reference and generate a dashboard.",
            "task_mode": "dashboard",
            "product_limit": 5,
        }
    )

    assert result["retrieval_mode"] == "internal_only"
    assert result["quantitative_analysis"]["status"] == "validated"
    assert calls_started == {"sales", "products", "monthly"}
    assert "collector_findings" not in result
    assert "analyst_findings" not in result
    assert "report" not in result
