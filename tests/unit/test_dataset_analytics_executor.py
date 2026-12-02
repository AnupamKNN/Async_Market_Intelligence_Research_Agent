"""Tests for bounded-memory deterministic dataset analytics."""

from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook

from market_intelligence.schemas.dataset_analytics import (
    DatasetAnalyticsPlan,
)
from market_intelligence.services.dataset_analytics_executor import (
    DatasetAnalyticsExecutionError,
    execute_dataset_analytics,
)


@pytest.fixture
def sales_columns():
    return [
        {"normalized_name": "region", "inferred_type": "string"},
        {"normalized_name": "product", "inferred_type": "string"},
        {"normalized_name": "quantity", "inferred_type": "integer"},
        {"normalized_name": "sales_amount", "inferred_type": "number"},
        {"normalized_name": "order_date", "inferred_type": "date"},
    ]


def build_plan(payload: dict) -> DatasetAnalyticsPlan:
    return DatasetAnalyticsPlan.model_validate(payload)


def test_groups_filters_and_sorts_csv_records(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "sales.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10.50,2025-01-01\n"
        "South,Keyboard,3,7.25,2025-01-02\n"
        "North,Mouse,4,2.50,2025-01-03\n"
        "East,Laptop,1,100.00,2025-01-04\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "filters": [
                {
                    "column": "sales_amount",
                    "operator": "gt",
                    "value": "5",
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
                    "name": "average_sales",
                    "operation": "average",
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
            "limit": 10,
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert result["status"] == "completed"
    assert result["source_rows"] == 4
    assert result["matched_rows"] == 3
    assert result["group_count"] == 3

    assert result["results"] == [
        {
            "region": "East",
            "total_sales": "100",
            "average_sales": "100",
            "order_count": 1,
        },
        {
            "region": "North",
            "total_sales": "10.5",
            "average_sales": "10.5",
            "order_count": 1,
        },
        {
            "region": "South",
            "total_sales": "7.25",
            "average_sales": "7.25",
            "order_count": 1,
        },
    ]


def test_calculates_global_aggregations_with_decimal_precision(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "global.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10.10,2025-01-01\n"
        "South,Keyboard,3,20.20,2025-01-02\n"
        "North,Mouse,4,,2025-01-03\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "aggregations": [
                {
                    "name": "total_sales",
                    "operation": "sum",
                    "column": "sales_amount",
                },
                {
                    "name": "average_sales",
                    "operation": "average",
                    "column": "sales_amount",
                },
                {
                    "name": "minimum_sales",
                    "operation": "min",
                    "column": "sales_amount",
                },
                {
                    "name": "maximum_sales",
                    "operation": "max",
                    "column": "sales_amount",
                },
                {
                    "name": "unique_products",
                    "operation": "distinct_count",
                    "column": "product",
                },
                {
                    "name": "order_count",
                    "operation": "count",
                },
            ]
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    aggregate = result["results"][0]

    assert aggregate["total_sales"] == "30.3"
    assert aggregate["average_sales"] == "15.15"
    assert aggregate["minimum_sales"] == "10.1"
    assert aggregate["maximum_sales"] == "20.2"
    assert aggregate["unique_products"] == 3
    assert aggregate["order_count"] == 3


def test_global_aggregations_handle_zero_matching_rows(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "empty_result.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\nNorth,Laptop,2,10,2025-01-01\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "filters": [
                {
                    "column": "region",
                    "operator": "eq",
                    "value": "South",
                }
            ],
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
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert result["source_rows"] == 1
    assert result["matched_rows"] == 0
    assert result["group_count"] == 1

    assert result["results"] == [
        {
            "total_sales": None,
            "order_count": 0,
        }
    ]


def test_grouped_analytics_return_no_groups_when_nothing_matches(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "no_groups.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\nNorth,Laptop,2,10,2025-01-01\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "filters": [
                {
                    "column": "region",
                    "operator": "eq",
                    "value": "South",
                }
            ],
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "order_count",
                    "operation": "count",
                }
            ],
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert result["matched_rows"] == 0
    assert result["group_count"] == 0
    assert result["results"] == []


def test_rejects_group_count_exceeding_memory_limit(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "many_groups.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10,2025-01-01\n"
        "South,Keyboard,3,20,2025-01-02\n"
        "East,Mouse,4,30,2025-01-03\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "order_count",
                    "operation": "count",
                }
            ],
        }
    )

    with pytest.raises(
        DatasetAnalyticsExecutionError,
        match="maximum number of groups",
    ):
        execute_dataset_analytics(
            path,
            "csv",
            plan,
            sales_columns,
            max_groups=2,
        )


def test_rejects_distinct_value_tracking_exceeding_limit(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "many_distinct.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10,2025-01-01\n"
        "North,Keyboard,3,20,2025-01-02\n"
        "North,Mouse,4,30,2025-01-03\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "aggregations": [
                {
                    "name": "unique_products",
                    "operation": "distinct_count",
                    "column": "product",
                }
            ]
        }
    )

    with pytest.raises(
        DatasetAnalyticsExecutionError,
        match="maximum retained distinct-value",
    ):
        execute_dataset_analytics(
            path,
            "csv",
            plan,
            sales_columns,
            max_distinct_values=2,
        )


def test_rejects_plan_referencing_nonexistent_column(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "unknown.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\nNorth,Laptop,2,10,2025-01-01\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "aggregations": [
                {
                    "name": "total_sales",
                    "operation": "sum",
                    "column": "missing_column",
                }
            ]
        }
    )

    from market_intelligence.services.dataset_analytics_validator import (
        DatasetAnalyticsValidationError,
    )

    with pytest.raises(DatasetAnalyticsValidationError):
        execute_dataset_analytics(
            path,
            "csv",
            plan,
            sales_columns,
        )


def test_xlsx_native_values_produce_consistent_numeric_results(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "sales.xlsx"

    workbook = Workbook()
    worksheet = workbook.active

    worksheet.append(["Region", "Product", "Quantity", "Sales Amount", "Order Date"])

    worksheet.append(["North", "Laptop", 2, 10.10, date(2025, 1, 1)])
    worksheet.append(["North", "Keyboard", 3, 20.20, date(2025, 1, 2)])

    workbook.save(path)

    plan = build_plan(
        {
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
        }
    )

    result = execute_dataset_analytics(
        path,
        "xlsx",
        plan,
        sales_columns,
    )

    assert result["results"] == [
        {
            "region": "North",
            "total_sales": "30.3",
            "total_quantity": "5",
        }
    ]


def test_applies_null_filter_to_missing_values(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "null_filter.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,,2025-01-01\n"
        "South,Keyboard,3,20,2025-01-02\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
            "filters": [
                {
                    "column": "sales_amount",
                    "operator": "is_null",
                }
            ],
            "aggregations": [
                {
                    "name": "matching_rows",
                    "operation": "count",
                }
            ],
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert result["matched_rows"] == 1
    assert result["results"][0]["matching_rows"] == 1


def test_applies_multi_column_sorting_with_nulls_last(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "sort.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10,2025-01-01\n"
        "North,Keyboard,3,10,2025-01-02\n"
        "South,Mouse,4,,2025-01-03\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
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
                },
                {
                    "field": "region",
                    "direction": "asc",
                },
            ],
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert [row["region"] for row in result["results"]] == [
        "North",
        "South",
    ]


def test_limits_returned_results_and_marks_truncation(
    tmp_path: Path,
    sales_columns,
) -> None:
    path = tmp_path / "top_regions.csv"

    path.write_text(
        "Region,Product,Quantity,Sales Amount,Order Date\n"
        "North,Laptop,2,10,2025-01-01\n"
        "South,Keyboard,3,20,2025-01-02\n"
        "East,Mouse,4,30,2025-01-03\n",
        encoding="utf-8",
    )

    plan = build_plan(
        {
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
            "limit": 2,
        }
    )

    result = execute_dataset_analytics(
        path,
        "csv",
        plan,
        sales_columns,
    )

    assert result["group_count"] == 3
    assert result["returned_group_count"] == 2
    assert result["truncated"] is True
    assert [row["region"] for row in result["results"]] == [
        "East",
        "South",
    ]
