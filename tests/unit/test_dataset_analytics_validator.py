"""Tests for independent uploaded-dataset analytics plan validation."""

import pytest

from market_intelligence.schemas.dataset_analytics import (
    DatasetAnalyticsPlan,
)
from market_intelligence.services.dataset_analytics_validator import (
    DatasetAnalyticsValidationError,
    validate_dataset_analytics_plan,
)


@pytest.fixture
def dataset_columns():
    return [
        {"normalized_name": "product", "inferred_type": "string"},
        {"normalized_name": "region", "inferred_type": "string"},
        {"normalized_name": "quantity", "inferred_type": "integer"},
        {"normalized_name": "sales_amount", "inferred_type": "number"},
        {"normalized_name": "active", "inferred_type": "boolean"},
        {"normalized_name": "order_date", "inferred_type": "date"},
        {"normalized_name": "order_timestamp", "inferred_type": "datetime"},
        {"normalized_name": "optional_field", "inferred_type": "unknown"},
    ]


def test_accepts_valid_grouped_analytics_plan(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "order_date",
                    "operator": "between",
                    "value": ["2025-01-01", "2025-12-31"],
                },
                {
                    "column": "active",
                    "operator": "eq",
                    "value": True,
                },
            ],
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "total_sales",
                    "operation": "sum",
                    "column": "sales_amount",
                },
                {
                    "name": "average_quantity",
                    "operation": "average",
                    "column": "quantity",
                },
                {
                    "name": "product_count",
                    "operation": "distinct_count",
                    "column": "product",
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

    validated = validate_dataset_analytics_plan(plan, dataset_columns)

    assert validated is plan


def test_rejects_nonexistent_grouping_column(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "group_by": ["unknown_region"],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="Unknown dataset column",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_sum_on_string_column(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "aggregations": [
                {
                    "name": "invalid_total",
                    "operation": "sum",
                    "column": "product",
                }
            ]
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="requires a numeric column",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_average_on_boolean_column(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "aggregations": [
                {
                    "name": "average_active",
                    "operation": "average",
                    "column": "active",
                }
            ]
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="requires a numeric column",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_contains_on_numeric_column(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "sales_amount",
                    "operator": "contains",
                    "value": "100",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="requires a string column",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_incompatible_numeric_filter_value(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "sales_amount",
                    "operator": "gt",
                    "value": "not-a-number",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="must be numeric",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_accepts_numeric_csv_style_filter_strings(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "quantity",
                    "operator": "gte",
                    "value": "10",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_fractional_integer_filter(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "quantity",
                    "operator": "eq",
                    "value": "2.5",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="must be integral",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_reversed_between_boundaries(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "order_date",
                    "operator": "between",
                    "value": ["2025-12-31", "2025-01-01"],
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="lower bound exceeds",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_non_iso_date_filter(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "order_date",
                    "operator": "eq",
                    "value": "01-31-2025",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="Invalid ISO date",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_unknown_type_for_non_null_filter(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "optional_field",
                    "operator": "eq",
                    "value": "anything",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="unknown type",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)


def test_allows_null_checks_on_unknown_type(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "filters": [
                {
                    "column": "optional_field",
                    "operator": "is_null",
                }
            ],
            "aggregations": [{"name": "rows", "operation": "count"}],
        }
    )

    validate_dataset_analytics_plan(plan, dataset_columns)


def test_rejects_aggregation_name_collision_with_group_column(dataset_columns):
    plan = DatasetAnalyticsPlan.model_validate(
        {
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "region",
                    "operation": "count",
                }
            ],
        }
    )

    with pytest.raises(
        DatasetAnalyticsValidationError,
        match="conflict with grouping columns",
    ):
        validate_dataset_analytics_plan(plan, dataset_columns)
