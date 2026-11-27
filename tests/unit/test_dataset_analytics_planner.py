"""Tests for the uploaded-dataset analytics planner."""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from market_intelligence.orchestration import dataset_analytics_planner
from market_intelligence.schemas.dataset_analytics import DatasetAnalyticsPlan
from market_intelligence.services.dataset_analytics_context import (
    UploadedDatasetContext,
)
from market_intelligence.services.dataset_analytics_validator import (
    DatasetAnalyticsValidationError,
)


@pytest.fixture
def dataset_context(tmp_path: Path):
    return UploadedDatasetContext(
        dataset_id=uuid4(),
        dataset_name="Sales Dataset",
        file_path=tmp_path / "private_sales.csv",
        file_format="csv",
        row_count=100,
        column_count=3,
        columns=(
            {
                "column_name": "Region",
                "normalized_name": "region",
                "inferred_type": "string",
                "null_count": 0,
                "distinct_count": 4,
            },
            {
                "column_name": "Sales Amount",
                "normalized_name": "sales_amount",
                "inferred_type": "number",
                "null_count": 2,
                "distinct_count": 80,
            },
            {
                "column_name": "Quantity",
                "normalized_name": "quantity",
                "inferred_type": "integer",
                "null_count": 0,
                "distinct_count": 12,
            },
        ),
    )


@pytest.fixture
def fake_settings():
    return SimpleNamespace(
        supervisor_llm_provider="groq",
        supervisor_llm_model="test-model",
        supervisor_llm_temperature=0.0,
    )


class FakeStructuredModel:
    """Minimal dictionary-schema model for planner tests."""

    def __init__(self, response):
        self.responses = response if isinstance(response, list) else [response]
        self.messages = None
        self.schema = None
        self.method = None
        self.include_raw = None
        self.calls = 0

    def with_structured_output(
        self,
        schema,
        *,
        method,
        include_raw=False,
    ):
        self.schema = schema
        self.method = method
        self.include_raw = include_raw
        return self

    async def ainvoke(self, messages):
        self.messages = messages
        index = min(self.calls, len(self.responses) - 1)
        response = self.responses[index]
        self.calls += 1

        if self.include_raw:
            return {
                "raw": None,
                "parsed": response,
                "parsing_error": None,
            }

        return response


@pytest.mark.asyncio
async def test_planner_generates_and_validates_structured_plan(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    response = {
        "group_by": ["region"],
        "aggregations": [
            {
                "name": "total_sales",
                "operation": "sum",
                "column": "sales_amount",
            },
            {
                "name": "total_quantity",
                "operation": "sum",
                "column": "quantity",
            },
        ],
        "sort_by": [
            {
                "field": "total_sales",
                "direction": "desc",
            }
        ],
        "limit": 20,
        "rationale": "Compare sales and quantity by region.",
    }

    fake_model = FakeStructuredModel(response)

    def fake_create_chat_model(settings, **kwargs):
        assert settings is fake_settings
        assert kwargs["provider"] == "groq"
        assert kwargs["model"] == "test-model"
        assert kwargs["temperature"] == 0.0
        return fake_model

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        fake_create_chat_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    result = await planner(
        {
            "question": "Compare total sales by region.",
        }
    )

    assert result["uploaded_dataset_analytics_status"] == "planned"

    plan = DatasetAnalyticsPlan.model_validate(result["uploaded_dataset_analytics_plan"])

    assert plan.group_by == ["region"]
    assert plan.aggregations[0].name == "total_sales"

    assert fake_model.schema == DatasetAnalyticsPlan.model_json_schema()
    assert fake_model.method == "function_calling"
    assert fake_model.include_raw is True
    assert fake_model.calls == 1

    assert isinstance(fake_model.messages[0], SystemMessage)
    assert isinstance(fake_model.messages[1], HumanMessage)


@pytest.mark.asyncio
async def test_planner_does_not_expose_private_file_path_or_raw_records(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    fake_model = FakeStructuredModel(
        {
            "aggregations": [
                {
                    "name": "total_rows",
                    "operation": "count",
                }
            ]
        }
    )

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        lambda settings, **kwargs: fake_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    await planner(
        {
            "question": "Count the dataset records.",
        }
    )

    human_message = fake_model.messages[1]
    prompt = human_message.content

    assert str(dataset_context.file_path) not in prompt
    assert str(dataset_context.dataset_id) not in prompt
    assert "raw_records" not in prompt
    assert "private_sales.csv" not in prompt

    assert "region" in prompt
    assert "sales_amount" in prompt
    assert "inferred_type" in prompt
    assert "row_count" in prompt


@pytest.mark.asyncio
async def test_planner_rejects_a_hallucinated_column(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    fake_model = FakeStructuredModel(
        {
            "aggregations": [
                {
                    "name": "total_profit",
                    "operation": "sum",
                    "column": "profit",
                }
            ]
        }
    )

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        lambda settings, **kwargs: fake_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="Unknown dataset column",
    ):
        await planner(
            {
                "question": "Calculate total profit.",
            }
        )

    assert fake_model.calls == 2
    assert "validation_errors" in fake_model.messages[1].content


@pytest.mark.asyncio
async def test_planner_corrects_missing_column_and_trims_rationale(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    invalid_plan = {
        "aggregations": [
            {"name": "total_revenue", "operation": "sum"}
        ],
        "rationale": "Needs correction.",
    }

    corrected_plan = {
        "group_by": ["region"],
        "aggregations": [
            {
                "name": "total_revenue",
                "operation": "sum",
                "column": "sales_amount",
            }
        ],
        "limit": 20,
        "rationale": "A" * 650,
    }

    fake_model = FakeStructuredModel([invalid_plan, corrected_plan])

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        lambda settings, **kwargs: fake_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    result = await planner(
        {"question": "Calculate total sales by region."}
    )

    plan = DatasetAnalyticsPlan.model_validate(
        result["uploaded_dataset_analytics_plan"]
    )

    assert fake_model.calls == 2
    assert plan.aggregations[0].column == "sales_amount"
    assert plan.rationale == "A" * 500
    assert result["uploaded_dataset_analytics_status"] == "planned"
    assert "validation_errors" in fake_model.messages[1].content


@pytest.mark.asyncio
async def test_planner_does_not_guess_missing_aggregation_column(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    invalid_plan = {
        "aggregations": [
            {"name": "total_revenue", "operation": "sum"}
        ]
    }

    fake_model = FakeStructuredModel([invalid_plan, invalid_plan])

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        lambda settings, **kwargs: fake_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    with pytest.raises(ValueError, match="column"):
        await planner(
            {"question": "Calculate total revenue."}
        )

    assert fake_model.calls == 2


@pytest.mark.asyncio
async def test_planner_rejects_empty_question(
    monkeypatch,
    dataset_context,
    fake_settings,
):
    fake_model = FakeStructuredModel(
        {
            "aggregations": [
                {
                    "name": "total_rows",
                    "operation": "count",
                }
            ]
        }
    )

    monkeypatch.setattr(
        dataset_analytics_planner,
        "create_chat_model",
        lambda settings, **kwargs: fake_model,
    )

    planner = dataset_analytics_planner.create_dataset_analytics_planner_node(
        fake_settings,
        dataset_context,
    )

    with pytest.raises(ValueError, match="research question is required"):
        await planner({"question": "   "})

    assert fake_model.messages is None
