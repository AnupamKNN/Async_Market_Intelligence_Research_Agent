"""Bounded-memory, deterministic analytics for uploaded datasets."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from functools import cmp_to_key
from pathlib import Path
from typing import Any, Literal

from market_intelligence.ingestion.dataset_parser import (
    DatasetParseError,
    iter_dataset_records,
)
from market_intelligence.schemas.dataset_analytics import (
    AggregationSpec,
    DatasetAnalyticsPlan,
    DatasetFilter,
)
from market_intelligence.services.dataset_analytics_validator import (
    validate_dataset_analytics_plan,
)

MAX_ANALYTICS_GROUPS = 10_000
MAX_ANALYTICS_DISTINCT_VALUES = 50_000

NUMERIC_TYPES = {"integer", "number"}


class DatasetAnalyticsExecutionError(ValueError):
    """Raised when deterministic dataset analytics cannot be completed."""


@dataclass(slots=True)
class _AggregationState:
    """Incremental state for one aggregation in one group."""

    total: Decimal = Decimal("0")
    count: int = 0
    value: Any = None
    distinct_values: set[Any] = field(default_factory=set)


@dataclass(slots=True)
class _GroupState:
    """Incremental state for one group."""

    group_values: dict[str, Any]
    metrics: dict[str, _AggregationState]


def _is_null(value: object) -> bool:
    """Treat None and empty or whitespace-only strings as null."""

    return value is None or (isinstance(value, str) and not value.strip())


def _to_decimal(value: object, column_name: str) -> Decimal:
    """Convert a numeric source value into a finite Decimal."""

    if isinstance(value, bool):
        raise DatasetAnalyticsExecutionError(
            f"Boolean value encountered in numeric column '{column_name}'."
        )

    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise DatasetAnalyticsExecutionError(
            f"Unable to convert column '{column_name}' to a numeric value."
        ) from exc

    if not number.is_finite():
        raise DatasetAnalyticsExecutionError(
            f"Non-finite numeric value encountered in column '{column_name}'."
        )

    return number


def _to_datetime(value: object, column_name: str) -> datetime:
    """Convert date or datetime values into comparable datetime values.

    Timezone-aware values are normalized to UTC and made timezone-naive.
    Timezone-naive source values retain their original wall-clock values.
    Date-only values are represented as midnight.
    """

    if isinstance(value, datetime):
        result = value

    elif isinstance(value, date):
        result = datetime.combine(value, time.min)

    elif isinstance(value, str):
        text = value.strip()

        try:
            result = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed_date = date.fromisoformat(text)
            except ValueError as exc:
                raise DatasetAnalyticsExecutionError(
                    f"Invalid datetime value in column '{column_name}'."
                ) from exc

            result = datetime.combine(parsed_date, time.min)

    else:
        raise DatasetAnalyticsExecutionError(f"Invalid datetime value in column '{column_name}'.")

    if result.tzinfo is not None:
        result = result.astimezone(UTC).replace(tzinfo=None)

    return result


def _coerce_typed_value(
    value: object,
    inferred_type: str,
    column_name: str,
) -> Any:
    """Convert CSV strings and XLSX native values into canonical types."""

    if _is_null(value):
        return None

    if inferred_type == "integer":
        number = _to_decimal(value, column_name)

        if number != number.to_integral_value():
            raise DatasetAnalyticsExecutionError(
                f"Non-integral value encountered in integer column '{column_name}'."
            )

        return int(number)

    if inferred_type == "number":
        return _to_decimal(value, column_name)

    if inferred_type == "boolean":
        if isinstance(value, bool):
            return value

        if isinstance(value, str):
            normalized = value.strip().casefold()

            if normalized == "true":
                return True

            if normalized == "false":
                return False

        raise DatasetAnalyticsExecutionError(f"Invalid boolean value in column '{column_name}'.")

    if inferred_type == "date":
        if isinstance(value, datetime):
            return value.date()

        if isinstance(value, date):
            return value

        if isinstance(value, str):
            try:
                return date.fromisoformat(value.strip())
            except ValueError as exc:
                raise DatasetAnalyticsExecutionError(
                    f"Invalid date value in column '{column_name}'."
                ) from exc

        raise DatasetAnalyticsExecutionError(f"Invalid date value in column '{column_name}'.")

    if inferred_type == "datetime":
        return _to_datetime(value, column_name)

    if inferred_type == "string":
        return str(value)

    if inferred_type == "unknown":
        raise DatasetAnalyticsExecutionError(
            f"Unexpected non-null value in unknown-type column '{column_name}'."
        )

    raise DatasetAnalyticsExecutionError(
        f"Unsupported inferred type '{inferred_type}' for column '{column_name}'."
    )


def _filter_matches(
    record: Mapping[str, object],
    item: DatasetFilter,
    column_types: Mapping[str, str],
) -> bool:
    """Evaluate one validated filter using type-aware comparisons."""

    raw_value = record.get(item.column)

    if item.operator == "is_null":
        return _is_null(raw_value)

    if item.operator == "is_not_null":
        return not _is_null(raw_value)

    # Match SQL-like null semantics for other filter operators.
    if _is_null(raw_value):
        return False

    inferred_type = column_types[item.column]

    value = _coerce_typed_value(
        raw_value,
        inferred_type,
        item.column,
    )

    try:
        if item.operator in {"contains", "not_contains"}:
            needle = str(item.value).casefold()
            matched = needle in value.casefold()

            return matched if item.operator == "contains" else not matched

        if item.operator in {"in", "not_in"}:
            candidates = [
                _coerce_typed_value(
                    candidate,
                    inferred_type,
                    item.column,
                )
                for candidate in item.value
            ]

            matched = value in candidates

            return matched if item.operator == "in" else not matched

        if item.operator == "between":
            lower, upper = [
                _coerce_typed_value(
                    candidate,
                    inferred_type,
                    item.column,
                )
                for candidate in item.value
            ]

            return lower <= value <= upper

        expected = _coerce_typed_value(
            item.value,
            inferred_type,
            item.column,
        )

        if item.operator == "eq":
            return value == expected

        if item.operator == "ne":
            return value != expected

        if item.operator == "gt":
            return value > expected

        if item.operator == "gte":
            return value >= expected

        if item.operator == "lt":
            return value < expected

        if item.operator == "lte":
            return value <= expected

    except TypeError as exc:
        raise DatasetAnalyticsExecutionError(
            f"Incompatible filter values for column '{item.column}'."
        ) from exc

    raise DatasetAnalyticsExecutionError(f"Unsupported filter operator '{item.operator}'.")


def _record_matches_filters(
    record: Mapping[str, object],
    filters: Sequence[DatasetFilter],
    column_types: Mapping[str, str],
) -> bool:
    """Apply all filters using AND semantics."""

    return all(_filter_matches(record, item, column_types) for item in filters)


def _create_group(
    plan: DatasetAnalyticsPlan,
    group_values: dict[str, Any],
) -> _GroupState:
    """Create empty incremental aggregation states."""

    metrics: dict[str, _AggregationState] = {}

    for item in plan.aggregations:
        metrics[item.name] = _AggregationState()

    return _GroupState(
        group_values=group_values,
        metrics=metrics,
    )


def _update_aggregation(
    state: _AggregationState,
    specification: AggregationSpec,
    record: Mapping[str, object],
    column_types: Mapping[str, str],
    distinct_entry_count: list[int],
    max_distinct_values: int,
) -> None:
    """Update one aggregation using a single matching record."""

    if specification.operation == "count" and specification.column is None:
        state.count += 1
        return

    column_name = specification.column

    if column_name is None:
        raise DatasetAnalyticsExecutionError(
            f"Aggregation '{specification.name}' requires a column."
        )

    raw_value = record.get(column_name)

    if _is_null(raw_value):
        return

    inferred_type = column_types[column_name]

    value = _coerce_typed_value(
        raw_value,
        inferred_type,
        column_name,
    )

    operation = specification.operation

    if operation == "count":
        state.count += 1

    elif operation in {"sum", "average"}:
        if inferred_type not in NUMERIC_TYPES:
            raise DatasetAnalyticsExecutionError(
                f"Aggregation '{operation}' requires a numeric column."
            )

        number = Decimal(value)

        state.total += number
        state.count += 1

    elif operation == "min":
        if state.count == 0 or value < state.value:
            state.value = value

        state.count += 1

    elif operation == "max":
        if state.count == 0 or value > state.value:
            state.value = value

        state.count += 1

    elif operation == "distinct_count":
        if value not in state.distinct_values:
            if distinct_entry_count[0] >= max_distinct_values:
                raise DatasetAnalyticsExecutionError(
                    "The analytics plan exceeds the maximum retained "
                    f"distinct-value entries of {max_distinct_values}."
                )

            state.distinct_values.add(value)
            distinct_entry_count[0] += 1

    else:
        raise DatasetAnalyticsExecutionError(f"Unsupported aggregation operation '{operation}'.")


def _serialize_value(value: Any) -> Any:
    """Convert supported analytical values into JSON-safe values."""

    if isinstance(value, Decimal):
        if value == 0:
            return "0"

        formatted = format(value, "f")

        if "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".")

        return formatted

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, date):
        return value.isoformat()

    return value


def _finalize_aggregation(
    state: _AggregationState,
    specification: AggregationSpec,
) -> Any:
    """Return native typed values for sorting and final serialization."""

    operation = specification.operation

    if operation == "count":
        return state.count

    if operation == "sum":
        return state.total if state.count > 0 else None

    if operation == "average":
        if state.count == 0:
            return None

        return state.total / Decimal(state.count)

    if operation in {"min", "max"}:
        if state.count == 0:
            return None

        return state.value

    if operation == "distinct_count":
        return len(state.distinct_values)

    raise DatasetAnalyticsExecutionError(f"Unsupported aggregation operation '{operation}'.")


def _compare_result_rows(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    sort_fields: Sequence[Any],
) -> int:
    """Compare result rows while consistently placing nulls last."""

    for specification in sort_fields:
        field_name = specification.field
        left_value = left.get(field_name)
        right_value = right.get(field_name)

        if left_value is None and right_value is None:
            continue

        if left_value is None:
            return 1

        if right_value is None:
            return -1

        if left_value == right_value:
            continue

        result = -1 if left_value < right_value else 1

        if specification.direction == "desc":
            result = -result

        return result

    return 0


def execute_dataset_analytics(
    path: Path,
    file_format: Literal["csv", "xlsx"],
    plan: DatasetAnalyticsPlan,
    columns: Sequence[Mapping[str, Any]],
    *,
    max_groups: int = MAX_ANALYTICS_GROUPS,
    max_distinct_values: int = MAX_ANALYTICS_DISTINCT_VALUES,
) -> dict[str, Any]:
    """
    Execute a validated dataset analytics plan in bounded memory.

    Records are streamed once. Only aggregate group state and bounded
    distinct-value sets are retained.

    Raises:
        DatasetAnalyticsExecutionError: If parsing, conversion, grouping,
            or resource limits prevent safe completion.
    """

    if max_groups < 1 or max_distinct_values < 1:
        raise ValueError("Analytics resource limits must be positive.")

    if not isinstance(plan, DatasetAnalyticsPlan):
        raise TypeError("plan must be a DatasetAnalyticsPlan instance.")

    validate_dataset_analytics_plan(plan, columns)

    column_types = {column["normalized_name"]: column["inferred_type"] for column in columns}

    groups: dict[tuple[Any, ...], _GroupState] = {}

    # Global aggregation must return a row even when filters match nothing.
    if not plan.group_by:
        groups[()] = _create_group(plan, {})

    source_rows = 0
    matched_rows = 0
    distinct_entry_count = [0]

    try:
        for record in iter_dataset_records(path, file_format):
            source_rows += 1

            if not _record_matches_filters(
                record,
                plan.filters,
                column_types,
            ):
                continue

            matched_rows += 1

            group_values = {
                name: _coerce_typed_value(
                    record.get(name),
                    column_types[name],
                    name,
                )
                for name in plan.group_by
            }

            group_key = tuple(group_values[name] for name in plan.group_by)

            if group_key not in groups:
                if len(groups) >= max_groups:
                    raise DatasetAnalyticsExecutionError(
                        "The analytics plan exceeds the maximum number "
                        f"of groups ({max_groups}). Reduce grouping cardinality "
                        "or apply more selective filters."
                    )

                groups[group_key] = _create_group(
                    plan,
                    group_values,
                )

            group = groups[group_key]

            for specification in plan.aggregations:
                _update_aggregation(
                    group.metrics[specification.name],
                    specification,
                    record,
                    column_types,
                    distinct_entry_count,
                    max_distinct_values,
                )

    except DatasetParseError as exc:
        raise DatasetAnalyticsExecutionError(f"Unable to read the uploaded dataset: {exc}") from exc

    finalized_rows: list[dict[str, Any]] = []

    for group in groups.values():
        # Preserve native values until sorting is complete.
        result_row = dict(group.group_values)

        for specification in plan.aggregations:
            result_row[specification.name] = _finalize_aggregation(
                group.metrics[specification.name],
                specification,
            )

        finalized_rows.append(result_row)

    if plan.sort_by:
        finalized_rows.sort(
            key=cmp_to_key(
                lambda left, right: _compare_result_rows(
                    left,
                    right,
                    plan.sort_by,
                )
            )
        )

    total_groups = len(finalized_rows)

    # Serialize only after all comparisons and sorting are complete.
    serialized_rows = [
        {name: _serialize_value(value) for name, value in result_row.items()}
        for result_row in finalized_rows
    ]

    results = serialized_rows[: plan.limit]

    return {
        "status": "completed",
        "source_rows": source_rows,
        "matched_rows": matched_rows,
        "group_count": total_groups,
        "returned_group_count": len(results),
        "limit": plan.limit,
        "truncated": total_groups > len(results),
        "group_by": list(plan.group_by),
        "aggregations": [
            specification.model_dump(mode="json") for specification in plan.aggregations
        ],
        "filters": [item.model_dump(mode="json") for item in plan.filters],
        "sort_by": [item.model_dump(mode="json") for item in plan.sort_by],
        "results": results,
        "limitations": [
            (
                "Timezone-aware timestamps are normalized to UTC. "
                "Timezone-naive timestamps retain their source wall-clock values."
            )
        ],
    }
