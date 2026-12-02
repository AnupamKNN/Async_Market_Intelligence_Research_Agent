"""Create a portable dashboard snapshot from a completed research result."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any


def _as_scalar(value: Any) -> str | int | float | bool | None:
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    return str(value)[:200]


def _build_filters(analytics: dict[str, Any]) -> list[dict[str, Any]]:
    group_by = analytics.get("group_by", [])
    rows = analytics.get("results", [])
    if not isinstance(group_by, list) or not isinstance(rows, list):
        return []

    filters = []
    for column in group_by[:5]:
        options = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            value = _as_scalar(row.get(column))
            key = (type(value).__name__, str(value))
            if value is not None and key not in seen:
                seen.add(key)
                options.append(value)
            if len(options) >= 100:
                break
        filters.append({"column": str(column), "options": options})
    return filters


def _build_kpis(analytics: dict[str, Any], internal_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Build KPI cards from uploaded-dataset analytics or built-in retail metrics."""

    labels = (
        ("source_rows", "Source rows"),
        ("matched_rows", "Matched rows"),
        ("group_count", "Groups found"),
        ("returned_group_count", "Groups returned"),
    )
    uploaded_kpis = [
        {"key": key, "label": label, "value": analytics[key]}
        for key, label in labels
        if type(analytics.get(key)) in (int, float)
        and (type(analytics.get(key)) is not float or math.isfinite(analytics[key]))
    ]
    if uploaded_kpis:
        return uploaded_kpis

    overview = internal_data.get("dataset_overview") or {}
    sales = internal_data.get("sales_summary") or {}
    retail_labels = (
        ("total_records", "Transactions", overview.get("total_records")),
        ("unique_invoices", "Invoices", overview.get("unique_invoices")),
        ("unique_customers", "Customers", overview.get("unique_customers")),
        ("unique_products", "Products", overview.get("unique_products")),
        ("unique_countries", "Countries", overview.get("unique_countries")),
        ("net_line_value", "Net sales", sales.get("net_line_value")),
    )
    output: list[dict[str, Any]] = []
    for key, label, raw_value in retail_labels:
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            output.append({"key": key, "label": label, "value": value})
    return output



def _dataset_display_name(dataset_name: str | None) -> str | None:
    """Return a readable title for a meaningful registered dataset name."""

    if not isinstance(dataset_name, str) or not dataset_name.strip():
        return None

    raw_name = dataset_name.strip().replace("\\", "/").rsplit("/", maxsplit=1)[-1]
    stem = Path(raw_name).stem
    tokens = re.findall(r"[A-Za-z0-9]+", stem)
    ignored = {
        "sample", "demo", "dataset", "data", "file", "upload", "uploaded",
        "source", "export", "workbook", "sheet", "csv", "xlsx", "xls",
        "my", "your", "new", "test", "example", "input", "output",
        "raw", "cleaned", "processed", "final", "transactions", "records",
    }
    meaningful = [token for token in tokens if token.casefold() not in ignored]
    if not meaningful:
        return None

    acronyms = {"uci", "crm", "erp", "pos", "sku", "hr", "ai", "kpi", "sql"}
    words = [
        token.upper() if token.casefold() in acronyms else token.capitalize()
        for token in meaningful
    ]
    return " ".join(words)[:85]


def _humanize_metric(value: Any) -> str | None:
    """Convert an aggregate name or source column into a concise metric label."""

    if not isinstance(value, str) or not value.strip():
        return None

    tokens = re.findall(r"[A-Za-z0-9]+", value.replace("camelCase", "camel Case"))
    aggregate_suffixes = {
        "sum", "avg", "average", "mean", "count", "min", "max",
        "distinct", "total", "n", "value",
    }
    while tokens and tokens[-1].casefold() in aggregate_suffixes:
        tokens.pop()
    if not tokens:
        return None

    aliases = {
        "net_line_value": "Net Sales",
        "net_sales": "Net Sales",
        "revenue": "Revenue",
        "sales": "Sales",
        "order": "Orders",
        "orders": "Orders",
        "order_id": "Orders",
        "invoice": "Invoices",
        "invoices": "Invoices",
        "customer": "Customers",
        "customers": "Customers",
        "quantity": "Quantity",
        "units": "Units",
        "profit": "Profit",
        "margin": "Margin",
        "cost": "Cost",
        "price": "Price",
        "rating": "Rating",
        "score": "Score",
        "count": "Count",
        "amount": "Amount",
    }
    normalized = "_".join(token.casefold() for token in tokens)
    if normalized in aliases:
        return aliases[normalized]
    if len(tokens) == 1 and tokens[0].casefold() in aliases:
        return aliases[tokens[0].casefold()]
    return " ".join(token.capitalize() for token in tokens)


def _analytics_domain_title(
    analytics: dict[str, Any],
    charts: list[dict[str, Any]],
    analytics_plan: dict[str, Any] | None = None,
) -> str | None:
    """Infer a dashboard title from the executed plan and actual chart metadata."""

    plan = analytics_plan if isinstance(analytics_plan, dict) else {}

    group_by = analytics.get("group_by") or plan.get("group_by") or []
    aggregations = analytics.get("aggregations") or plan.get("aggregations") or []
    group_by = group_by if isinstance(group_by, list) else []
    aggregations = aggregations if isinstance(aggregations, list) else []

    metrics: list[str] = []

    def add_metric(raw_value: Any) -> None:
        metric = _humanize_metric(raw_value)
        if metric and metric.casefold() not in {item.casefold() for item in metrics}:
            metrics.append(metric)

    for item in aggregations:
        if not isinstance(item, dict):
            continue
        add_metric(item.get("column"))
        if not metrics or not item.get("column"):
            add_metric(item.get("name"))

    # The executor's chart titles are derived from aggregation names (e.g.
    # "Revenue Sum", "Orders Sum"). Use them when metadata was compacted.
    for chart in charts:
        if not isinstance(chart, dict):
            continue
        chart_title = str(chart.get("title") or "").strip()
        if re.search(r"(?:^|[\s_-])(?:sum|avg|average|mean|count|min|max|total)$", chart_title, re.I):
            add_metric(chart_title)

    dimensions = [
        str(value).strip().replace("_", " ").replace("-", " ").title()
        for value in group_by[:3]
        if isinstance(value, str) and value.strip()
    ]

    # Recover a grouping dimension from chart axes if the plan/result metadata
    # is absent from an older or compacted job result.
    if not dimensions:
        for chart in charts:
            if not isinstance(chart, dict):
                continue
            axis = chart.get("x_axis_title")
            if isinstance(axis, str) and axis.strip():
                normalized_axis = axis.strip().casefold()
                if normalized_axis not in {"dataset", "index", "value", "x"}:
                    dimension = axis.strip().replace("_", " ").replace("-", " ").title()
                    if dimension.casefold() not in {item.casefold() for item in dimensions}:
                        dimensions.append(dimension)
            if len(dimensions) >= 3:
                break

    if not metrics and not dimensions:
        return None

    metric_text = " & ".join(metrics[:3])
    dimension_adjectives = {
        "region": "Regional",
        "country": "Geographic",
        "month": "Monthly",
        "date": "Time-Based",
        "product": "Product",
        "category": "Category",
        "customer": "Customer",
        "supplier": "Supplier",
        "channel": "Channel",
        "segment": "Segment",
        "department": "Department",
        "status": "Status",
    }

    if len(dimensions) == 1:
        dimension = dimensions[0]
        adjective = dimension_adjectives.get(dimension.casefold(), dimension)
        if metric_text:
            return f"{adjective} {metric_text} Dashboard"[:100]
        return f"{adjective} Insights Dashboard"[:100]

    if dimensions and metric_text:
        return f"{metric_text} by {' & '.join(dimensions)} Dashboard"[:100]
    if metric_text:
        return f"{metric_text} Dashboard"[:100]
    return f"{' & '.join(dimensions)} Insights Dashboard"[:100]


def _build_dashboard_title(
    question: str,
    charts: list[dict[str, Any]],
    dataset_name: str | None = None,
    *,
    internal_data: dict[str, Any] | None = None,
    uploaded_analytics: dict[str, Any] | None = None,
    uploaded_analytics_plan: dict[str, Any] | None = None,
) -> str:
    """Name dashboards from the source filename or the dataset's actual metrics."""

    dataset_title = _dataset_display_name(dataset_name)
    if dataset_title:
        return f"{dataset_title} Dashboard"[:100]

    normalized_question = " ".join(question.split()).strip(" .?!")
    question_tokens = re.findall(r"[A-Za-z0-9]+", normalized_question)
    prompt_starts_with_action = bool(
        question_tokens
        and question_tokens[0].casefold()
        in {"use", "generate", "create", "build", "make", "please"}
    )
    if not prompt_starts_with_action and 3 <= len(question_tokens) <= 8:
        return normalized_question[:80]

    generic_terms = {
        "use", "this", "image", "visual", "reference", "as", "a", "an", "the",
        "and", "generate", "create", "build", "make", "dashboard", "for", "me",
        "selected", "uploaded", "upload", "dataset", "data", "file", "attached",
        "provided", "please", "using", "with", "from", "based", "on", "my",
    }
    meaningful_question_tokens = [
        token for token in question_tokens if token.casefold() not in generic_terms
    ]
    if 2 <= len(meaningful_question_tokens) <= 8:
        return f"{' '.join(token.capitalize() for token in meaningful_question_tokens)} Dashboard"[:100]

    overview = (internal_data or {}).get("dataset_overview") or {}
    retail_signature = {
        "total_records",
        "unique_invoices",
        "unique_products",
        "unique_customers",
        "unique_countries",
    }
    has_uploaded_analytics = bool(
        isinstance(uploaded_analytics, dict)
        and (
            uploaded_analytics.get("results")
            or uploaded_analytics.get("source_rows") is not None
        )
    )
    if (
        not has_uploaded_analytics
        and isinstance(overview, dict)
        and retail_signature.issubset(overview)
    ):
        return "Online Retail Dashboard"

    analytics_title = _analytics_domain_title(
        uploaded_analytics or {},
        charts,
        uploaded_analytics_plan,
    )
    if analytics_title:
        return analytics_title

    chart_titles = " ".join(
        str(chart.get("title") or "")
        for chart in charts
        if isinstance(chart, dict)
    ).casefold()
    if "supplier" in chart_titles and "compliance" in chart_titles:
        return "Supplier Compliance Dashboard"
    if "sentiment" in chart_titles or "feedback" in chart_titles or "review" in chart_titles:
        return "Sentiment Insights Dashboard"
    if "churn" in chart_titles:
        return "Customer Insights Dashboard"
    if "attrition" in chart_titles or "employee" in chart_titles or "workforce" in chart_titles:
        return "Workforce Analytics Dashboard"
    if "inventory" in chart_titles or "stock level" in chart_titles:
        return "Inventory Dashboard"

    # An uploaded dataset should never be relabelled as a sales dashboard merely
    # because one or more chart titles contain the words revenue, orders or sales.
    if dataset_name or has_uploaded_analytics:
        return "Dataset Insights Dashboard"

    if any(term in chart_titles for term in ("sales", "revenue", "orders", "products")):
        return "Sales Performance Dashboard"
    return "Dataset Insights Dashboard"


def build_dashboard_snapshot(
    question: str,
    result: dict[str, Any],
    *,
    dataset_name: str | None = None,
) -> dict[str, Any]:
    """Build a self-contained dashboard snapshot from research output."""

    visualizations = result.get("visualizations") or {}
    if not isinstance(visualizations, dict):
        visualizations = {}
    charts = visualizations.get("charts", [])
    if not isinstance(charts, list):
        charts = []

    analytics = result.get("uploaded_dataset_analytics") or {}
    if not isinstance(analytics, dict):
        analytics = {}
    internal_data = result.get("internal_data") or {}
    if not isinstance(internal_data, dict):
        internal_data = {}

    plan = result.get("uploaded_dataset_analytics_plan") or {}
    if not isinstance(plan, dict):
        plan = {}

    title = _build_dashboard_title(
        question,
        charts,
        dataset_name,
        internal_data=internal_data,
        uploaded_analytics=analytics,
        uploaded_analytics_plan=plan,
    )
    safe_charts = [chart for chart in charts if isinstance(chart, dict)]
    if not safe_charts and not (
        isinstance(analytics.get("results"), list) and analytics["results"]
    ):
        raise ValueError("This research result does not contain dashboard-ready analytical data.")

    group_by = analytics.get("group_by", [])
    aggregations = analytics.get("aggregations", [])
    rows = analytics.get("results", [])
    group_by = group_by if isinstance(group_by, list) else []
    aggregations = aggregations if isinstance(aggregations, list) else []
    rows = rows if isinstance(rows, list) else []

    analytics_columns = list(
        dict.fromkeys(
            [
                *(str(column) for column in group_by),
                *[
                    str(item["name"])
                    for item in aggregations
                    if isinstance(item, dict) and item.get("name")
                ],
            ]
        )
    )[:20]

    warnings = visualizations.get("warnings", [])
    if not isinstance(warnings, list):
        warnings = []

    description = plan.get("rationale")
    if not isinstance(description, str) or not description.strip():
        description = "Generated from validated dataset metrics and interactive visualizations."

    return {
        "schema_version": 1,
        "title": title,
        "source_dataset_name": dataset_name,
        "question": question,
        "description": description,
        "kpis": _build_kpis(analytics, internal_data),
        "charts": safe_charts,
        "filters": _build_filters(analytics),
        "group_by": [str(value) for value in group_by[:5]],
        "analytics_rows": [
            {str(key): _as_scalar(value) for key, value in row.items()}
            for row in rows[:500]
            if isinstance(row, dict)
        ],
        "analytics_columns": analytics_columns,
        "analytics_summary": {
            key: analytics.get(key)
            for key in (
                "source_rows",
                "matched_rows",
                "group_count",
                "returned_group_count",
                "truncated",
                "limitations",
            )
            if key in analytics
        },
        "report": str(result.get("report") or ""),
        "design_spec": result.get("dashboard_design_spec"),
        "visualization_warnings": [str(warning)[:500] for warning in warnings[:30]],
    }
def build_dashboard_snapshot_for_save(
    question: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    """Rebuild a saveable snapshot while retaining the worker's source name."""

    generated = result.get("dashboard")
    dataset_name = result.get("dataset_name")
    if isinstance(generated, dict):
        dataset_name = dataset_name or generated.get("source_dataset_name")

    try:
        return build_dashboard_snapshot(
            question,
            result,
            dataset_name=dataset_name if isinstance(dataset_name, str) else None,
        )
    except ValueError:
        if isinstance(generated, dict) and generated.get("charts"):
            return dict(generated)
        raise
