"""Structured and restricted analytics plan for uploaded datasets."""

import math
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ColumnName = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]*$",
    ),
]

MetricName = Annotated[
    str,
    Field(
        min_length=1,
        max_length=48,
        pattern=r"^[a-z][a-z0-9_]*$",
    ),
]

FilterOperator = Literal[
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "not_contains",
    "in",
    "not_in",
    "between",
    "is_null",
    "is_not_null",
]

AggregationOperation = Literal[
    "count",
    "sum",
    "average",
    "min",
    "max",
    "distinct_count",
]

SortDirection = Literal["asc", "desc"]


def _is_finite_scalar(value: Any) -> bool:
    """Accept only finite JSON-compatible scalar values."""

    if type(value) in (str, int, bool):
        return True

    if type(value) is float:
        return math.isfinite(value)

    return False


class DatasetFilter(BaseModel):
    """A restricted filter condition against one dataset column."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    column: ColumnName
    operator: FilterOperator
    value: Any = None

    @model_validator(mode="after")
    def validate_filter_value(self):
        """Validate the structure and safety of the filter value."""

        null_operators = {"is_null", "is_not_null"}

        if self.operator in null_operators:
            if self.value is not None:
                raise ValueError("Null-check operators must not include a filter value.")

            return self

        if self.value is None:
            raise ValueError("This filter operator requires a non-null value.")

        if self.operator in {"in", "not_in"}:
            if (
                not isinstance(self.value, list)
                or not 1 <= len(self.value) <= 100
                or not all(_is_finite_scalar(item) for item in self.value)
            ):
                raise ValueError("IN filters require between 1 and 100 scalar values.")

            return self

        if self.operator == "between":
            if (
                not isinstance(self.value, list)
                or len(self.value) != 2
                or not all(_is_finite_scalar(item) for item in self.value)
            ):
                raise ValueError("BETWEEN filters require exactly two scalar values.")

            return self

        if not _is_finite_scalar(self.value):
            raise ValueError("Filter values must be finite scalar values.")

        if self.operator in {"contains", "not_contains"}:
            if not isinstance(self.value, str):
                raise ValueError("String containment filters require a string value.")

        return self


class AggregationSpec(BaseModel):
    """A deterministic aggregation over one column or the entire row set."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: MetricName
    operation: AggregationOperation
    column: ColumnName | None = None

    @model_validator(mode="after")
    def validate_aggregation(self):
        """Require columns for column-dependent operations."""

        if self.operation != "count" and self.column is None:
            raise ValueError(f"Aggregation '{self.operation}' requires a column.")

        return self


class SortSpec(BaseModel):
    """Sort grouped or aggregated results."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    field: ColumnName
    direction: SortDirection = "desc"


class DatasetAnalyticsPlan(BaseModel):
    """Validated declarative plan for user-uploaded dataset analytics."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    filters: list[DatasetFilter] = Field(
        default_factory=list,
        max_length=10,
        description="Conditions applied before grouping and aggregation.",
    )

    group_by: list[ColumnName] = Field(
        default_factory=list,
        max_length=5,
        description="Columns used to group the filtered dataset.",
    )

    aggregations: list[AggregationSpec] = Field(
        min_length=1,
        max_length=10,
        description="Metrics calculated for each group or the entire dataset.",
    )

    sort_by: list[SortSpec] = Field(
        default_factory=list,
        max_length=5,
        description="Ordering applied to the aggregated result.",
    )

    limit: int = Field(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of result groups returned.",
    )

    rationale: str = Field(
        default="",
        max_length=500,
        description="Brief explanation of the selected analytical approach.",
    )

    @model_validator(mode="after")
    def validate_plan(self):
        """Validate uniqueness and cross-reference consistency."""

        if len(set(self.group_by)) != len(self.group_by):
            raise ValueError("group_by columns must be unique.")

        metric_names = [item.name for item in self.aggregations]

        if len(set(metric_names)) != len(metric_names):
            raise ValueError("Aggregation names must be unique.")

        sort_fields = [item.field for item in self.sort_by]

        if len(set(sort_fields)) != len(sort_fields):
            raise ValueError("Sort fields must be unique.")

        available_sort_fields = set(self.group_by) | set(metric_names)

        invalid_sort_fields = set(sort_fields) - available_sort_fields

        if invalid_sort_fields:
            raise ValueError(
                "Sort fields must reference a group_by column or "
                f"aggregation name: {sorted(invalid_sort_fields)}."
            )

        return self
