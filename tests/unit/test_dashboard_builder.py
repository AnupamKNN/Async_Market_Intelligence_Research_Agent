import pytest

from market_intelligence.services.dashboard_builder import (
    build_dashboard_snapshot,
    build_dashboard_snapshot_for_save,
)


def test_dashboard_snapshot_preserves_charts_kpis_filters_and_analytical_rows():
    result = {
        "report": "## Research findings\nEvidence-backed summary.",
        "visualizations": {
            "charts": [
                {
                    "id": "sales-by-region",
                    "title": "Sales by Region",
                    "chart_type": "bar",
                    "series": [],
                }
            ],
            "warnings": ["Some groups were omitted."],
        },
        "uploaded_dataset_analytics_plan": {
            "rationale": "Compare net sales across regions and channels."
        },
        "uploaded_dataset_analytics": {
            "status": "completed",
            "source_rows": 1200,
            "matched_rows": 1150,
            "group_count": 4,
            "returned_group_count": 4,
            "group_by": ["region", "channel"],
            "aggregations": [
                {"name": "net_sales", "operation": "sum", "column": "sales"}
            ],
            "results": [
                {"region": "North", "channel": "Online", "net_sales": 25000.5},
                {"region": "South", "channel": "Retail", "net_sales": 18000.0},
                {"region": "North", "channel": "Online", "net_sales": 25000.5},
            ],
            "limitations": [],
        },
    }

    snapshot = build_dashboard_snapshot(
        "  Compare sales by region and channel!  ",
        result,
    )

    assert snapshot["title"] == "Compare sales by region and channel"
    assert snapshot["description"] == "Compare net sales across regions and channels."
    assert snapshot["kpis"] == [
        {"key": "source_rows", "label": "Source rows", "value": 1200},
        {"key": "matched_rows", "label": "Matched rows", "value": 1150},
        {"key": "group_count", "label": "Groups found", "value": 4},
        {"key": "returned_group_count", "label": "Groups returned", "value": 4},
    ]
    assert [item["column"] for item in snapshot["filters"]] == ["region", "channel"]
    assert snapshot["filters"][0]["options"] == ["North", "South"]
    assert snapshot["analytics_columns"] == ["region", "channel", "net_sales"]
    assert len(snapshot["analytics_rows"]) == 3
    assert snapshot["charts"][0]["id"] == "sales-by-region"
    assert snapshot["report"].startswith("## Research findings")
    assert snapshot["visualization_warnings"] == ["Some groups were omitted."]


def test_dashboard_snapshot_rejects_results_without_dashboard_ready_data():
    with pytest.raises(ValueError, match="dashboard-ready analytical data"):
        build_dashboard_snapshot("A research question", {})


def test_dashboard_snapshot_handles_malformed_analytics_collections():
    snapshot = build_dashboard_snapshot(
        "Retail overview",
        {
            "visualizations": {"charts": [{"id": "chart-1", "series": []}]},
            "uploaded_dataset_analytics": {
                "status": "completed",
                "group_by": None,
                "aggregations": "invalid",
                "results": None,
            },
        },
    )

    assert snapshot["group_by"] == []
    assert snapshot["analytics_rows"] == []
    assert snapshot["analytics_columns"] == []
    assert snapshot["filters"] == []



def test_dashboard_snapshot_uses_data_led_title_for_reference_only_prompt():
    snapshot = build_dashboard_snapshot(
        "Use this image as a reference and generate a dashboard for me.",
        {
            "visualizations": {
                "charts": [
                    {"id": "monthly-sales", "title": "Monthly Net Sales"},
                    {"id": "top-products", "title": "Top Products by Net Sales Value"},
                ]
            }
        },
    )

    assert snapshot["title"] == "Sales Performance Dashboard"


def test_dashboard_snapshot_builds_kpis_from_internal_retail_metrics():
    snapshot = build_dashboard_snapshot(
        "Use this image as a reference and generate a dashboard for me.",
        {
            "visualizations": {
                "charts": [
                    {"id": "monthly-sales-trend", "title": "Monthly Net Sales", "series": []},
                    {"id": "top-products", "title": "Top Products by Net Sales Value", "series": []},
                ]
            },
            "internal_data": {
                "dataset_overview": {
                    "total_records": 1044848,
                    "unique_invoices": 53628,
                    "unique_customers": 5942,
                    "unique_products": 5304,
                    "unique_countries": 43,
                },
                "sales_summary": {"net_line_value": "18909762.1180"},
            },
        },
    )

    assert snapshot["title"] == "Online Retail Dashboard"
    assert [item["label"] for item in snapshot["kpis"]] == [
        "Transactions", "Invoices", "Customers", "Products", "Countries", "Net sales"
    ]
    assert snapshot["report"] == ""


def test_dashboard_snapshot_uses_uploaded_dataset_name_for_title():
    snapshot = build_dashboard_snapshot(
        "Use this image as a visual reference and generate a dashboard.",
        {
            "visualizations": {
                "charts": [
                    {"id": "monthly-sales", "title": "Monthly Sales", "series": []}
                ]
            }
        },
        dataset_name="online_retail.csv",
    )

    assert snapshot["title"] == "Online Retail Dashboard"


def test_dashboard_snapshot_humanizes_dataset_names_with_separators():
    snapshot = build_dashboard_snapshot(
        "Generate a dashboard.",
        {"visualizations": {"charts": [{"id": "chart-1", "title": "Value by Segment", "series": []}]}},
        dataset_name="customer_churn_dataset.xlsx",
    )

    assert snapshot["title"] == "Customer Churn Dashboard"


def test_dashboard_snapshot_uses_chart_domain_when_dataset_name_is_generic():
    snapshot = build_dashboard_snapshot(
        "Generate a dashboard.",
        {"visualizations": {"charts": [{"id": "sentiment", "title": "Customer Sentiment by Rating", "series": []}]}},
        dataset_name="sample_dataset.csv",
    )

    assert snapshot["title"] == "Sentiment Insights Dashboard"


def test_dashboard_snapshot_does_not_mislabel_custom_upload_as_online_retail():
    snapshot = build_dashboard_snapshot(
        "Generate a dashboard for the uploaded data.",
        {
            "visualizations": {
                "charts": [
                    {"id": "churn", "title": "Customer Churn by Segment", "series": []}
                ]
            },
            "uploaded_dataset_analytics": {"results": [{"segment": "A", "count": 10}]},
            "internal_data": {
                "dataset_overview": {
                    "total_records": 1000,
                    "unique_invoices": 50,
                    "unique_products": 100,
                    "unique_customers": 300,
                    "unique_countries": 20,
                }
            },
        },
        dataset_name="sample_dataset.csv",
    )

    assert snapshot["title"] == "Customer Insights Dashboard"


def test_generic_sample_filename_uses_dataset_metrics_in_dashboard_title():
    result = {
        "visualizations": {
            "charts": [
                {"id": "revenue", "title": "Revenue Sum", "series": []},
                {"id": "orders", "title": "Orders Sum", "series": []},
            ]
        },
        "uploaded_dataset_analytics": {
            "group_by": ["region"],
            "aggregations": [
                {"name": "revenue_sum", "operation": "sum", "column": "revenue"},
                {"name": "orders_sum", "operation": "sum", "column": "orders"},
            ],
            "results": [
                {"region": "East", "revenue_sum": 2300, "orders_sum": 20},
                {"region": "West", "revenue_sum": 1800, "orders_sum": 15},
            ],
        },
    }

    snapshot = build_dashboard_snapshot(
        "Use this image as a visual reference and generate a dashboard for the selected dataset.",
        result,
        dataset_name="sample_dataset.csv",
    )

    assert snapshot["title"] == "Regional Revenue & Orders Dashboard"
    assert snapshot["source_dataset_name"] == "sample_dataset.csv"


def test_dataset_name_with_generic_prefix_keeps_meaningful_domain():
    snapshot = build_dashboard_snapshot(
        "Generate a dashboard.",
        {"visualizations": {"charts": [{"id": "chart", "title": "Value", "series": []}]}},
        dataset_name="sample_customer_churn_data.csv",
    )

    assert snapshot["title"] == "Customer Churn Dashboard"


def test_saved_dashboard_snapshot_reuses_dataset_name_and_recomputes_title():
    result = {
        "dashboard": {
            "schema_version": 1,
            "title": "Sales Performance Dashboard",
            "source_dataset_name": "sample_dataset.csv",
            "charts": [
                {"id": "revenue", "title": "Revenue Sum", "series": []},
                {"id": "orders", "title": "Orders Sum", "series": []},
            ],
        },
        "visualizations": {
            "charts": [
                {"id": "revenue", "title": "Revenue Sum", "series": []},
                {"id": "orders", "title": "Orders Sum", "series": []},
            ]
        },
        "uploaded_dataset_analytics": {
            "group_by": ["region"],
            "aggregations": [
                {"name": "revenue_sum", "operation": "sum", "column": "revenue"},
                {"name": "orders_sum", "operation": "sum", "column": "orders"},
            ],
            "results": [{"region": "East", "revenue_sum": 2300, "orders_sum": 20}],
        },
    }

    snapshot = build_dashboard_snapshot_for_save(
        "Use this image as a visual reference and generate a dashboard for the selected dataset.",
        result,
    )

    assert snapshot["title"] == "Regional Revenue & Orders Dashboard"


def test_generic_original_filename_uses_analytics_plan_and_chart_axes_for_title():
    snapshot = build_dashboard_snapshot(
        "Use this image as a visual reference and generate a dashboard for the selected dataset.",
        {
            "visualizations": {
                "charts": [
                    {
                        "id": "revenue",
                        "title": "Revenue Sum",
                        "x_axis_title": "region",
                        "y_axis_title": "Sum revenue",
                        "series": [],
                    },
                    {
                        "id": "orders",
                        "title": "Orders Sum",
                        "x_axis_title": "region",
                        "y_axis_title": "Sum orders",
                        "series": [],
                    },
                ]
            },
            "uploaded_dataset_analytics": {
                "source_rows": 4,
                "matched_rows": 4,
                "group_count": 2,
                "results": [
                    {"region": "East", "revenue_sum": 2300, "orders_sum": 20},
                    {"region": "West", "revenue_sum": 1800, "orders_sum": 15},
                ],
            },
            "uploaded_dataset_analytics_plan": {
                "group_by": ["region"],
                "aggregations": [
                    {"name": "revenue_sum", "operation": "sum", "column": "revenue"},
                    {"name": "orders_sum", "operation": "sum", "column": "orders"},
                ],
            },
        },
        dataset_name="sample_dataset.csv",
    )

    assert snapshot["title"] == "Regional Revenue & Orders Dashboard"
    assert snapshot["source_dataset_name"] == "sample_dataset.csv"


def test_uploaded_dataset_never_uses_sales_fallback_without_sales_metadata():
    snapshot = build_dashboard_snapshot(
        "Use this image as a visual reference and generate a dashboard.",
        {
            "visualizations": {
                "charts": [
                    {"id": "revenue", "title": "Revenue", "series": []},
                    {"id": "orders", "title": "Orders", "series": []},
                ]
            },
            "uploaded_dataset_analytics": {
                "source_rows": 4,
                "matched_rows": 4,
                "group_count": 2,
                "results": [{"value": 1}],
            },
        },
        dataset_name="sample_dataset.csv",
    )

    assert snapshot["title"] == "Dataset Insights Dashboard"


def test_generic_upload_filename_is_ignored_when_deriving_dataset_title():
    result = {
        "visualizations": {
            "charts": [
                {"id": "revenue", "title": "Revenue Sum", "x_axis_title": "region", "series": []},
                {"id": "orders", "title": "Orders Sum", "x_axis_title": "region", "series": []},
            ]
        },
        "uploaded_dataset_analytics_plan": {
            "group_by": ["region"],
            "aggregations": [
                {"name": "revenue_sum", "operation": "sum", "column": "revenue"},
                {"name": "orders_sum", "operation": "sum", "column": "orders"},
            ],
        },
        "uploaded_dataset_analytics": {
            "source_rows": 4,
            "matched_rows": 4,
            "group_count": 2,
            "results": [{"region": "East"}, {"region": "West"}],
        },
    }

    snapshot = build_dashboard_snapshot(
        "Use this image as a visual reference and generate a dashboard.",
        result,
        dataset_name="my_upload.csv",
    )

    assert snapshot["title"] == "Regional Revenue & Orders Dashboard"
