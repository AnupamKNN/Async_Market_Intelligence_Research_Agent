"""Dataset-scoped chart planning and execution for research reports.

The LLM may propose chart *plans*. It must never supply chart data. All plotted
values are calculated here from the DataFrame belonging to the selected,
authorised dataset.

Dependencies: pandas
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Literal

import pandas as pd

ChartType = Literal["bar", "line", "scatter", "pie"]
Aggregation = Literal["sum", "mean", "median", "min", "max", "count"]

ALLOWED_CHART_TYPES = {"bar", "line", "scatter", "pie"}
ALLOWED_AGGREGATIONS = {"sum", "mean", "median", "min", "max", "count"}
MAX_CHARTS_PER_REPORT = 8
MAX_CATEGORIES = 30
MAX_PIE_CATEGORIES = 8
MIN_TIME_POINTS_FOR_LINE = 3


class DatasetGroundingError(ValueError):
    """A chart plan cannot be proven to belong to the selected dataset."""


@dataclass(frozen=True)
class ChartPlan:
    dataset_id: str
    title: str
    chart_type: ChartType
    x_field: str
    y_field: str | None
    aggregation: Aggregation = "sum"

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> ChartPlan:
        if not isinstance(raw, dict):
            raise DatasetGroundingError("Each chart plan must be an object.")
        required = ("dataset_id", "title", "chart_type", "x_field")
        missing = [key for key in required if not raw.get(key)]
        if missing:
            raise DatasetGroundingError(
                f"Chart plan is missing required fields: {', '.join(missing)}"
            )
        chart_type = str(raw["chart_type"]).lower()
        aggregation = str(raw.get("aggregation", "sum")).lower()
        if chart_type not in ALLOWED_CHART_TYPES:
            raise DatasetGroundingError(f"Unsupported chart type: {chart_type}")
        if aggregation not in ALLOWED_AGGREGATIONS:
            raise DatasetGroundingError(f"Unsupported aggregation: {aggregation}")
        return cls(
            dataset_id=str(raw["dataset_id"]),
            title=str(raw["title"]).strip()[:100],
            chart_type=chart_type,  # type: ignore[arg-type]
            x_field=str(raw["x_field"]),
            y_field=str(raw["y_field"]) if raw.get("y_field") else None,
            aggregation=aggregation,  # type: ignore[arg-type]
        )


def dataframe_fingerprint(df: pd.DataFrame) -> str:
    """Stable fingerprint for provenance and cache scoping."""
    hashed = pd.util.hash_pandas_object(df, index=True).values.tobytes()
    columns = json.dumps([str(c) for c in df.columns], ensure_ascii=False).encode()
    return sha256(columns + hashed).hexdigest()


def _is_date_field(series: pd.Series, field_name: str) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return True
    if not re.search(r"date|time|timestamp|month|day", field_name, re.I):
        return False
    parsed = pd.to_datetime(series, errors="coerce", utc=True)
    return len(series) > 0 and parsed.notna().mean() >= 0.80


def build_dataset_manifest(df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
    """Small schema-only context for an LLM planner; does not expose row data."""
    columns: list[dict[str, Any]] = []
    for name in df.columns:
        series = df[name]
        if pd.api.types.is_bool_dtype(series.dtype):
            semantic_type = "boolean"
        elif pd.api.types.is_numeric_dtype(series.dtype):
            semantic_type = "numeric"
        elif _is_date_field(series, str(name)):
            semantic_type = "datetime"
        elif series.nunique(dropna=True) <= min(30, max(10, len(df) // 2)):
            semantic_type = "categorical"
        else:
            semantic_type = "text"
        columns.append({
            "name": str(name),
            "dtype": str(series.dtype),
            "semantic_type": semantic_type,
            "null_count": int(series.isna().sum()),
            "unique_values": int(series.nunique(dropna=True)),
        })
    return {
        "dataset_id": dataset_id,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": columns,
    }


def dataset_only_planner_instructions(dataset_id: str, manifest: dict[str, Any]) -> str:
    """System/developer prompt fragment for the chart-planning model."""
    return f"""You are proposing chart specifications for one uploaded dataset.

STRICT SOURCE BOUNDARY:
- The only permitted source is uploaded dataset_id={dataset_id!r}.
- Dataset schema: {json.dumps(manifest, ensure_ascii=False)}
- Do not use platform/internal/demo/sample data, other datasets, previous jobs,
  conversation memory, web results, or assumed business metrics.
- Do not generate chart rows, series values, labels, totals, or observations.
- Return chart plans only. The backend calculates every plotted value.
- Every plan must include dataset_id exactly {dataset_id!r}.
- Every referenced field must appear in the supplied schema.
- Do not propose time trends unless the selected dataset has a valid date/time
  field with at least {MIN_TIME_POINTS_FOR_LINE} distinct timestamps.
- Do not invent product, customer, channel, geography, or season fields.
- If the schema does not support a useful chart, return an empty chart list.

Allowed chart types: bar, line, scatter, pie.
Allowed aggregations: sum, mean, median, min, max, count.
Return JSON: {{\"charts\":[{{\"dataset_id\":...,\"title\":...,\"chart_type\":...,
\"x_field\":...,\"y_field\":...,\"aggregation\":...}}]}}"""


def validate_chart_plan(plan: ChartPlan, df: pd.DataFrame, selected_dataset_id: str) -> None:
    if plan.dataset_id != selected_dataset_id:
        raise DatasetGroundingError("Chart plan dataset_id does not match the selected dataset.")
    if plan.x_field not in df.columns:
        raise DatasetGroundingError(f"Unknown x_field: {plan.x_field}")
    if plan.y_field is not None and plan.y_field not in df.columns:
        raise DatasetGroundingError(f"Unknown y_field: {plan.y_field}")
    if plan.aggregation != "count" and not plan.y_field:
        raise DatasetGroundingError("A y_field is required unless aggregation='count'.")
    if plan.y_field and plan.aggregation != "count":
        if not pd.api.types.is_numeric_dtype(df[plan.y_field].dtype):
            raise DatasetGroundingError(f"y_field must be numeric: {plan.y_field}")

    x = df[plan.x_field]
    if plan.chart_type == "line":
        if not _is_date_field(x, plan.x_field):
            raise DatasetGroundingError("Line charts require a valid date/time x_field.")
        dates = pd.to_datetime(x, errors="coerce", utc=True)
        if dates.dropna().nunique() < MIN_TIME_POINTS_FOR_LINE:
            raise DatasetGroundingError(
                f"A time trend requires at least {MIN_TIME_POINTS_FOR_LINE} distinct dates."
            )
    elif plan.chart_type == "scatter":
        if not pd.api.types.is_numeric_dtype(x.dtype):
            raise DatasetGroundingError("Scatter charts require a numeric x_field.")
        if not plan.y_field or not pd.api.types.is_numeric_dtype(df[plan.y_field].dtype):
            raise DatasetGroundingError("Scatter charts require a numeric y_field.")
    elif plan.chart_type == "pie":
        if pd.api.types.is_numeric_dtype(x.dtype):
            raise DatasetGroundingError("Pie charts require a categorical x_field.")
        if x.nunique(dropna=True) > MAX_PIE_CATEGORIES:
            raise DatasetGroundingError(
                f"Pie charts are limited to {MAX_PIE_CATEGORIES} categories."
            )


def _json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def execute_chart_plan(
    plan: ChartPlan,
    df: pd.DataFrame,
    selected_dataset_id: str,
) -> dict[str, Any]:
    """Validate and deterministically compute a chart from the selected DataFrame."""
    validate_chart_plan(plan, df, selected_dataset_id)
    working = df[[plan.x_field] + ([plan.y_field] if plan.y_field else [])].copy()

    if plan.chart_type == "line":
        working[plan.x_field] = pd.to_datetime(working[plan.x_field], errors="coerce", utc=True)
        working = working.dropna(subset=[plan.x_field])

    if plan.aggregation == "count":
        result = working.groupby(plan.x_field, dropna=False).size().rename("value").reset_index()
        value_field = "value"
    else:
        assert plan.y_field is not None
        grouped = working.groupby(plan.x_field, dropna=False)[plan.y_field]
        result = getattr(grouped, plan.aggregation)().reset_index()
        value_field = plan.y_field

    if plan.chart_type == "line":
        result = result.sort_values(plan.x_field)
    elif plan.chart_type in {"bar", "pie"}:
        result = result.sort_values(value_field, ascending=False)
    result = result.head(MAX_CATEGORIES)

    chart_data = [
        {plan.x_field: _json_value(row[plan.x_field]), value_field: _json_value(row[value_field])}
        for _, row in result.iterrows()
    ]
    fields = [plan.x_field] + ([plan.y_field] if plan.y_field else [])
    return {
        "id": sha256(f"{selected_dataset_id}|{plan.chart_type}|{plan.x_field}|{plan.y_field}|{plan.aggregation}".encode()).hexdigest()[:16],
        "title": plan.title,
        "chart_type": plan.chart_type,
        "x_key": plan.x_field,
        "series": [{"data_key": value_field, "label": value_field}],
        "data": chart_data,
        "source": {
            "kind": "uploaded_dataset",
            "dataset_id": selected_dataset_id,
            "dataset_fingerprint": dataframe_fingerprint(df),
            "columns": fields,
            "source_row_count": int(len(df)),
        },
    }


def build_grounded_charts(
    raw_plans: Iterable[dict[str, Any]],
    df: pd.DataFrame,
    selected_dataset_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Execute valid plans; reject invalid or duplicate plans with audit warnings."""
    charts: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen: set[tuple[str, str, str | None, str]] = set()
    for index, raw in enumerate(raw_plans):
        if index >= MAX_CHARTS_PER_REPORT:
            warnings.append(f"Ignored charts beyond the {MAX_CHARTS_PER_REPORT}-chart limit.")
            break
        try:
            plan = ChartPlan.from_mapping(raw)
            signature = (plan.chart_type, plan.x_field, plan.y_field, plan.aggregation)
            if signature in seen:
                warnings.append(f"Skipped duplicate chart plan: {plan.title}")
                continue
            chart = execute_chart_plan(plan, df, selected_dataset_id)
            seen.add(signature)
            charts.append(chart)
        except (DatasetGroundingError, KeyError, TypeError, ValueError) as exc:
            warnings.append(f"Rejected chart plan {index + 1}: {exc}")
    return charts, warnings


def filter_dataset_charts(
    charts: Iterable[dict[str, Any]], selected_dataset_id: str
) -> list[dict[str, Any]]:
    """Defense-in-depth: remove charts without matching uploaded-dataset provenance."""
    accepted: list[dict[str, Any]] = []
    for chart in charts:
        source = chart.get("source") if isinstance(chart, dict) else None
        if (
            isinstance(source, dict)
            and source.get("kind") == "uploaded_dataset"
            and source.get("dataset_id") == selected_dataset_id
            and isinstance(chart.get("data"), list)
        ):
            accepted.append(chart)
    return accepted


def verified_dataset_facts(df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
    """Deterministic facts safe to pass to the narrative writer."""
    numeric: dict[str, dict[str, float]] = {}
    for column in df.select_dtypes(include="number").columns:
        values = pd.to_numeric(df[column], errors="coerce").dropna()
        if not values.empty:
            numeric[str(column)] = {
                "sum": float(values.sum()),
                "mean": float(values.mean()),
                "min": float(values.min()),
                "max": float(values.max()),
            }
    return {
        "dataset_id": dataset_id,
        "row_count": int(len(df)),
        "columns": [str(c) for c in df.columns],
        "numeric_facts": numeric,
        "source_policy": "uploaded_dataset_only",
    }


NARRATIVE_WRITER_INSTRUCTIONS = """Write the research narrative using only the supplied verified_dataset_facts.
Do not mention or use internal, demo, sample, historical, cached, previous-job,
web, or other-dataset analytics. Do not create charts, chart JSON, Plotly specs,
Markdown chart blocks, or synthetic metric values. The server inserts charts
separately after provenance validation. If a requested analysis is unsupported
by the supplied columns/rows, explain that limitation instead of guessing."""
