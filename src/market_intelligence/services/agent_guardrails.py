"""Deterministic guardrails around agent inputs, tools and dashboard outputs."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

MAX_RESEARCH_QUESTION_CHARS = 5_000
MAX_DASHBOARD_CHARTS = 16
MAX_DASHBOARD_PAYLOAD_BYTES = 4 * 1024 * 1024
ALLOWED_MCP_PREFIXES = ("analytics__", "research__", "sentiment__")
ALLOWED_DASHBOARD_FIELDS = {
    "schema_version", "title", "source_dataset_name", "question", "description",
    "kpis", "charts", "filters", "group_by", "analytics_rows",
    "analytics_columns", "analytics_summary", "report", "design_spec",
    "visualization_warnings",
}
ALLOWED_CHART_FIELDS = {
    "id", "title", "description", "chart_type", "x_axis_title",
    "y_axis_title", "series", "source",
}
ALLOWED_CHART_SOURCE_FIELDS = {"kind", "dataset_id"}
ALLOWED_CHART_SOURCE_KINDS = {"uploaded_dataset", "internal_analytics"}


class AgentGuardrailError(ValueError):
    """Raised when an agent request or output violates an application policy."""


def validate_research_question(value: str) -> str:
    """Normalize user questions and reject empty, oversized or control-byte input."""

    if not isinstance(value, str):
        raise AgentGuardrailError("Question must be text.")
    normalized = value.strip()
    if not normalized:
        raise AgentGuardrailError("Question cannot be empty.")
    if len(normalized) > MAX_RESEARCH_QUESTION_CHARS:
        raise AgentGuardrailError(
            f"Question cannot exceed {MAX_RESEARCH_QUESTION_CHARS} characters."
        )
    if any(ord(character) < 32 and character not in "\n\r\t" for character in normalized):
        raise AgentGuardrailError("Question contains unsupported control characters.")
    return normalized


def validate_mcp_tool_registry(tools: Sequence[Any]) -> dict[str, Any]:
    """Validate discovered MCP tool names and reject duplicate/unknown namespaces."""

    registry: dict[str, Any] = {}
    for tool in tools:
        name = getattr(tool, "name", None)
        if not isinstance(name, str) or not name.strip():
            raise AgentGuardrailError("An MCP tool has no valid name.")
        if name in registry:
            raise AgentGuardrailError(f"Duplicate MCP tool name: {name}.")
        if not name.startswith(ALLOWED_MCP_PREFIXES):
            raise AgentGuardrailError(f"MCP tool namespace is not allowed: {name}.")
        registry[name] = tool
    return registry


def validate_dashboard_snapshot(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Allow only a bounded, JSON-serializable dashboard data contract."""

    if not isinstance(snapshot, Mapping):
        raise AgentGuardrailError("Dashboard output must be an object.")
    unexpected_fields = set(snapshot) - ALLOWED_DASHBOARD_FIELDS
    if unexpected_fields:
        raise AgentGuardrailError(
            f"Dashboard contains unsupported fields: {sorted(unexpected_fields)}."
        )

    title = snapshot.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 100:
        raise AgentGuardrailError("Dashboard title is missing or exceeds 100 characters.")

    charts = snapshot.get("charts", [])
    if not isinstance(charts, list) or len(charts) > MAX_DASHBOARD_CHARTS:
        raise AgentGuardrailError(
            f"A dashboard may contain at most {MAX_DASHBOARD_CHARTS} charts."
        )

    for index, chart in enumerate(charts):
        if not isinstance(chart, Mapping):
            raise AgentGuardrailError(f"Dashboard chart {index + 1} must be an object.")
        unexpected_chart_fields = set(chart) - ALLOWED_CHART_FIELDS
        if unexpected_chart_fields:
            # Field names are safe diagnostic metadata; never include chart values.
            unexpected_names = sorted(str(field) for field in unexpected_chart_fields)
            raise AgentGuardrailError(
                f"Dashboard chart {index + 1} contains unsupported fields: "
                f"{unexpected_names}."
            )
        if chart.get("chart_type") not in {"line", "bar", "scatter"}:
            raise AgentGuardrailError(f"Dashboard chart {index + 1} has an unsupported type.")

        # Chart provenance is part of the visualization contract. Keep it in
        # the validated snapshot so dataset-scoped rendering and auditing can
        # distinguish uploaded CSV charts from internal analytics charts.
        source = chart.get("source")
        if source is not None:
            if not isinstance(source, Mapping):
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} has invalid source provenance."
                )
            unexpected_source_fields = set(source) - ALLOWED_CHART_SOURCE_FIELDS
            if unexpected_source_fields:
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} contains unsupported source fields."
                )
            source_kind = source.get("kind")
            if source_kind not in ALLOWED_CHART_SOURCE_KINDS:
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} has an unsupported source kind."
                )
            dataset_id = source.get("dataset_id")
            if dataset_id is not None and (
                not isinstance(dataset_id, str)
                or not dataset_id.strip()
                or len(dataset_id) > 128
            ):
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} has an invalid source dataset ID."
                )
            if source_kind == "uploaded_dataset" and dataset_id is None:
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} is missing its source dataset ID."
                )

        series = chart.get("series", [])
        if not isinstance(series, list) or len(series) > 12:
            raise AgentGuardrailError(f"Dashboard chart {index + 1} has too many series.")
        for series_item in series:
            if not isinstance(series_item, Mapping):
                raise AgentGuardrailError(f"Dashboard chart {index + 1} has invalid series data.")
            if set(series_item) - {"name", "render_as", "data"}:
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} contains unsupported series fields."
                )
            points = series_item.get("data", [])
            if not isinstance(points, list) or len(points) > 2_000:
                raise AgentGuardrailError(
                    f"Dashboard chart {index + 1} exceeds the point limit."
                )
            for point in points:
                if not isinstance(point, Mapping):
                    raise AgentGuardrailError(
                        f"Dashboard chart {index + 1} contains an invalid data point."
                    )
                if set(point) - {"x", "y", "metadata"}:
                    raise AgentGuardrailError(
                        f"Dashboard chart {index + 1} contains unsupported data fields."
                    )

    try:
        encoded = json.dumps(snapshot, ensure_ascii=False, allow_nan=False, default=str).encode(
            "utf-8"
        )
    except (TypeError, ValueError) as exc:
        raise AgentGuardrailError("Dashboard output is not valid JSON data.") from exc
    if len(encoded) > MAX_DASHBOARD_PAYLOAD_BYTES:
        raise AgentGuardrailError("Dashboard output exceeds the 4 MB size limit.")

    # Return a detached JSON value so callers cannot mutate an unvalidated object.
    return json.loads(encoded)
