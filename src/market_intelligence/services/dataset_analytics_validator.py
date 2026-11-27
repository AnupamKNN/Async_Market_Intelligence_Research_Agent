"""Independent validation of declarative uploaded-dataset analytics plans."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from market_intelligence.schemas.dataset_analytics import (
    DatasetAnalyticsPlan,
)


class DatasetAnalyticsValidationError(ValueError):
    """Raised when an analytics plan is incompatible with its dataset."""


NUMERIC_TYPES = {"integer", "number"}

ORDERED_TYPES = {
    "integer",
    "number",
    "date",
    "datetime",
    "string",
}

SUPPORTED_COLUMN_TYPES = {
    "integer",
    "number",
    "boolean",
    "date",
    "datetime",
    "string",
    "unknown",
}


def _build_column_type_map(
    columns: Sequence[Mapping[str, Any]],
) -> dict[str, str]:
    """Build and validate a normalized column-name-to-type mapping."""

    column_types: dict[str, str] = {}

    for column in columns:
        try:
            name = column["normalized_name"]
            inferred_type = column["inferred_type"]
        except (KeyError, TypeError) as exc:
            raise DatasetAnalyticsValidationError("Dataset column metadata is incomplete.") from exc

        if not isinstance(name, str) or not isinstance(inferred_type, str):
            raise DatasetAnalyticsValidationError(
                "Dataset column metadata contains invalid values."
            )

        if inferred_type not in SUPPORTED_COLUMN_TYPES:
            raise DatasetAnalyticsValidationError(
                f"Unsupported inferred type '{inferred_type}' for column '{name}'."
            )

        if name in column_types:
            raise DatasetAnalyticsValidationError(
                f"Duplicate normalized column metadata: '{name}'."
            )

        column_types[name] = inferred_type

    if not column_types:
        raise DatasetAnalyticsValidationError(
            "The dataset does not contain any registered columns."
        )

    return column_types


def _require_column(
    name: str,
    column_types: dict[str, str],
) -> str:
    """Resolve a referenced column or reject an unknown reference."""

    inferred_type = column_types.get(name)

    if inferred_type is None:
        raise DatasetAnalyticsValidationError(f"Unknown dataset column: '{name}'.")

    return inferred_type


def _coerce_filter_value(
    value: Any,
    inferred_type: str,
    column_name: str,
) -> Any:
    """Validate and convert a filter scalar to its comparable type."""

    if inferred_type in NUMERIC_TYPES:
        if isinstance(value, bool):
            raise DatasetAnalyticsValidationError(
                f"Boolean values cannot filter numeric column '{column_name}'."
            )

        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise DatasetAnalyticsValidationError(
                f"Filter value for '{column_name}' must be numeric."
            ) from exc

        if not number.is_finite():
            raise DatasetAnalyticsValidationError(
                f"Filter value for '{column_name}' must be finite."
            )

        if inferred_type == "integer" and number != number.to_integral_value():
            raise DatasetAnalyticsValidationError(
                f"Filter value for integer column '{column_name}' must be integral."
            )

        return number

    if inferred_type == "boolean":
        if isinstance(value, bool):
            return value

        if isinstance(value, str) and value.casefold() in {"true", "false"}:
            return value.casefold() == "true"

        raise DatasetAnalyticsValidationError(
            f"Filter value for boolean column '{column_name}' must be true or false."
        )

    if inferred_type == "date":
        if not isinstance(value, str):
            raise DatasetAnalyticsValidationError(
                f"Filter value for date column '{column_name}' must be an ISO date."
            )

        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise DatasetAnalyticsValidationError(
                f"Invalid ISO date for column '{column_name}'."
            ) from exc

    if inferred_type == "datetime":
        if not isinstance(value, str):
            raise DatasetAnalyticsValidationError(
                f"Filter value for datetime column '{column_name}' must be an ISO datetime."
            )

        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise DatasetAnalyticsValidationError(
                f"Invalid ISO datetime for column '{column_name}'."
            ) from exc

    if inferred_type == "string":
        if not isinstance(value, str):
            raise DatasetAnalyticsValidationError(
                f"Filter value for string column '{column_name}' must be a string."
            )

        return value

    raise DatasetAnalyticsValidationError(
        f"Column '{column_name}' has unknown type and only supports null checks."
    )


def _validate_filters(
    plan: DatasetAnalyticsPlan,
    column_types: dict[str, str],
) -> None:
    """Validate every filter against its registered column type."""

    for item in plan.filters:
        inferred_type = _require_column(item.column, column_types)

        if item.operator in {"is_null", "is_not_null"}:
            continue

        if item.operator in {"contains", "not_contains"}:
            if inferred_type != "string":
                raise DatasetAnalyticsValidationError(
                    f"Operator '{item.operator}' requires a string column: '{item.column}'."
                )

        elif item.operator in {"gt", "gte", "lt", "lte", "between"}:
            if inferred_type not in ORDERED_TYPES:
                raise DatasetAnalyticsValidationError(
                    f"Operator '{item.operator}' is not supported for "
                    f"column '{item.column}' of type '{inferred_type}'."
                )

        if item.operator in {"in", "not_in"}:
            values = item.value

        elif item.operator == "between":
            values = item.value

        else:
            values = [item.value]

        converted = [_coerce_filter_value(value, inferred_type, item.column) for value in values]

        if item.operator == "between":
            try:
                if converted[0] > converted[1]:
                    raise DatasetAnalyticsValidationError(
                        f"BETWEEN lower bound exceeds its upper bound for column '{item.column}'."
                    )
            except TypeError as exc:
                raise DatasetAnalyticsValidationError(
                    f"BETWEEN boundaries for '{item.column}' are incompatible."
                ) from exc

        if item.operator in {"gt", "gte", "lt", "lte"}:
            if inferred_type not in ORDERED_TYPES:
                raise DatasetAnalyticsValidationError(
                    f"Ordered comparison is unsupported for '{item.column}'."
                )


def _validate_aggregations(
    plan: DatasetAnalyticsPlan,
    column_types: dict[str, str],
) -> None:
    """Validate column references and aggregation type compatibility."""

    group_names = set(plan.group_by)
    metric_names = {item.name for item in plan.aggregations}

    collisions = group_names.intersection(metric_names)

    if collisions:
        raise DatasetAnalyticsValidationError(
            f"Aggregation names conflict with grouping columns: {sorted(collisions)}."
        )

    for item in plan.aggregations:
        if item.operation == "count" and item.column is None:
            continue

        if item.column is None:
            raise DatasetAnalyticsValidationError(f"Aggregation '{item.name}' requires a column.")

        inferred_type = _require_column(item.column, column_types)

        if item.operation in {"sum", "average"}:
            if inferred_type not in NUMERIC_TYPES:
                raise DatasetAnalyticsValidationError(
                    f"Aggregation '{item.operation}' requires a numeric column. "
                    f"Column '{item.column}' has type '{inferred_type}'."
                )

        elif item.operation in {"min", "max"}:
            if inferred_type not in ORDERED_TYPES:
                raise DatasetAnalyticsValidationError(
                    f"Aggregation '{item.operation}' is unsupported for "
                    f"column '{item.column}' of type '{inferred_type}'."
                )

        elif item.operation == "distinct_count":
            # Distinct count is supported for every registered column type.
            continue

        elif item.operation == "count":
            # Count with a column means count non-null values in that column.
            continue


def validate_dataset_analytics_plan(
    plan: DatasetAnalyticsPlan,
    columns: Sequence[Mapping[str, Any]],
) -> DatasetAnalyticsPlan:
    """
    Validate an analytics plan against registered dataset column metadata.

    Returns the original plan when valid.

    Raises:
        DatasetAnalyticsValidationError: If a column is missing,
        an operation is incompatible with its data type, or the plan
        contains conflicting references.
    """

    if not isinstance(plan, DatasetAnalyticsPlan):
        raise TypeError("plan must be a DatasetAnalyticsPlan instance.")

    column_types = _build_column_type_map(columns)

    for name in plan.group_by:
        _require_column(name, column_types)

    _validate_filters(plan, column_types)
    _validate_aggregations(plan, column_types)

    return plan
