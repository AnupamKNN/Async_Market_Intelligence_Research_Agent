"""Tests for uploaded-dataset analytics plan schemas."""

import pytest
from pydantic import ValidationError

from market_intelligence.schemas.dataset_analytics import (
    DatasetAnalyticsPlan,
)


def test_accepts_valid_grouped_analytics_plan():
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "order_date",
                    "operator": "between",
                    "value": ["2025-01-01", "2025-12-31"],
                }
            ],
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "total_sales",
                    "operation": "sum",
                    "column": "sales_amount",
                },
                {
                    "name": "order_count",
                    "operation": "count",
                },
            ],
            "sort_by": [
                {
                    "field": "total_sales",
                    "direction": "desc",
                }
            ],
            "limit": 20,
        }
    )

    assert plan.group_by == ["region"]
    assert len(plan.aggregations) == 2
    assert plan.sort_by[0].field == "total_sales"
    assert plan.limit == 20


def test_accepts_global_row_count_without_column():
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "aggregations": [
                {
                    "name": "total_rows",
                    "operation": "count",
                }
            ]
        }
    )

    assert plan.aggregations[0].column is None


def test_rejects_sum_without_column():
    with pytest.raises(
        ValidationError,
        match="requires a column",
    ):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "total_sales",
                        "operation": "sum",
                    }
                ]
            }
        )


def test_rejects_unsupported_aggregation():
    with pytest.raises(ValidationError):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "median_sales",
                        "operation": "median",
                        "column": "sales_amount",
                    }
                ]
            }
        )


def test_rejects_duplicate_aggregation_names():
    with pytest.raises(
        ValidationError,
        match="Aggregation names must be unique",
    ):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "sales",
                        "operation": "sum",
                        "column": "sales_amount",
                    },
                    {
                        "name": "sales",
                        "operation": "average",
                        "column": "sales_amount",
                    },
                ]
            }
        )


def test_rejects_sorting_by_unavailable_field():
    with pytest.raises(
        ValidationError,
        match="Sort fields must reference",
    ):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "total_sales",
                        "operation": "sum",
                        "column": "sales_amount",
                    }
                ],
                "sort_by": [
                    {
                        "field": "unknown_column",
                        "direction": "desc",
                    }
                ],
            }
        )


def test_rejects_unknown_plan_fields():
    with pytest.raises(ValidationError):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "total_sales",
                        "operation": "sum",
                        "column": "sales_amount",
                    }
                ],
                "sql": "SELECT * FROM datasets",
            }
        )


def test_rejects_filter_with_invalid_in_values():
    with pytest.raises(
        ValidationError,
        match="IN filters require",
    ):
        DatasetAnalyticsPlan.model_validate(
            {
                "filters": [
                    {
                        "column": "region",
                        "operator": "in",
                        "value": [],
                    }
                ],
                "aggregations": [
                    {
                        "name": "total_rows",
                        "operation": "count",
                    }
                ],
            }
        )


def test_rejects_invalid_null_filter_value():
    with pytest.raises(
        ValidationError,
        match="Null-check operators",
    ):
        DatasetAnalyticsPlan.model_validate(
            {
                "filters": [
                    {
                        "column": "region",
                        "operator": "is_null",
                        "value": "unknown",
                    }
                ],
                "aggregations": [
                    {
                        "name": "total_rows",
                        "operation": "count",
                    }
                ],
            }
        )


def test_rejects_excessive_result_limit():
    with pytest.raises(ValidationError):
        DatasetAnalyticsPlan.model_validate(
            {
                "aggregations": [
                    {
                        "name": "total_rows",
                        "operation": "count",
                    }
                ],
                "limit": 10000,
            }
        )
