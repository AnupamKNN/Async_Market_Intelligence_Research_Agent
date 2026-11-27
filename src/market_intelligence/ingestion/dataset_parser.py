"""Parse and profile user-uploaded CSV and XLSX datasets."""

import csv
import hashlib
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile, ZipFile, is_zipfile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

MAX_DATASET_ROWS = 1_000_000
MAX_DATASET_COLUMNS = 500
MAX_DISTINCT_VALUES_PER_COLUMN = 10_000

_INTEGER_PATTERN = re.compile(r"^[+-]?(?:0|[1-9]\d*)$")
_NUMBER_PATTERN = re.compile(r"^[+-]?(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)$")

MAX_XLSX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
MAX_XLSX_ZIP_ENTRIES = 10_000
MAX_TOTAL_DISTINCT_VALUES = 50_000

REQUIRED_XLSX_MEMBERS = {
    "[Content_Types].xml",
    "xl/workbook.xml",
    "xl/_rels/workbook.xml.rels",
}


class DatasetParseError(ValueError):
    """Raised when an uploaded dataset cannot be parsed or validated."""


@dataclass(frozen=True, slots=True)
class ParsedColumn:
    ordinal_position: int
    column_name: str
    normalized_name: str
    inferred_type: str
    null_count: int
    distinct_count: int | None


@dataclass(frozen=True, slots=True)
class DatasetProfile:
    row_count: int
    column_count: int
    columns: tuple[ParsedColumn, ...]


@dataclass(slots=True)
class _ColumnState:
    name: str
    normalized_name: str
    inferred_type: str | None = None
    null_count: int = 0
    distinct_values: set[bytes] | None = None


def _is_null(value: object) -> bool:
    """Treat None and empty or whitespace-only strings as null."""

    return value is None or (isinstance(value, str) and not value.strip())


def _normalize_column_name(name: str, position: int) -> str:
    """Create a stable identifier suitable for database metadata."""

    normalized = re.sub(
        r"[^a-z0-9]+",
        "_",
        name.casefold(),
    ).strip("_")

    return normalized or f"column_{position + 1}"


def _prepare_columns(
    raw_headers: Sequence[object],
    max_columns: int,
) -> list[_ColumnState]:
    """Validate and normalize the source column headers."""

    headers = list(raw_headers)

    # Ignore trailing empty spreadsheet columns.
    while headers and _is_null(headers[-1]):
        headers.pop()

    if not headers:
        raise DatasetParseError("The dataset does not contain column headers.")

    if len(headers) > max_columns:
        raise DatasetParseError(f"The dataset exceeds the maximum of {max_columns} columns.")

    columns: list[_ColumnState] = []
    seen_names: set[str] = set()

    for position, value in enumerate(headers):
        name = f"column_{position + 1}" if _is_null(value) else str(value).strip()

        normalized_name = _normalize_column_name(name, position)

        if normalized_name in seen_names:
            raise DatasetParseError(f"Duplicate column name after normalization: {normalized_name}")

        seen_names.add(normalized_name)

        columns.append(
            _ColumnState(
                name=name,
                normalized_name=normalized_name,
                distinct_values=set(),
            )
        )

    return columns


def _infer_value_type(value: object) -> str:
    """Infer a conservative data type for an individual cell."""

    if isinstance(value, bool):
        return "boolean"

    if isinstance(value, datetime):
        return "datetime"

    if isinstance(value, date):
        return "date"

    if isinstance(value, int):
        return "integer"

    if isinstance(value, float):
        return "number"

    if not isinstance(value, str):
        return "string"

    text = value.strip()

    if text.casefold() in {"true", "false"}:
        return "boolean"

    # Leading zeros are deliberately preserved as identifiers.
    if _INTEGER_PATTERN.fullmatch(text):
        return "integer"

    if _NUMBER_PATTERN.fullmatch(text):
        return "number"

    # Recognize ISO datetime values before ISO dates.
    if "T" in text or " " in text:
        try:
            datetime.fromisoformat(text.replace("Z", "+00:00"))
            return "datetime"
        except ValueError:
            pass

    try:
        date.fromisoformat(text)
        return "date"
    except ValueError:
        return "string"


def _merge_types(
    current: str | None,
    incoming: str,
) -> str:
    """Combine observations without making unsafe type assumptions."""

    if current is None:
        return incoming

    if current == incoming:
        return current

    if {current, incoming} <= {"integer", "number"}:
        return "number"

    if {current, incoming} <= {"date", "datetime"}:
        return "datetime"

    return "string"


def _iter_validated_records(
    records: Iterable[Sequence[object]],
    columns: Sequence[_ColumnState],
    *,
    max_rows: int,
) -> Iterator[list[object]]:
    """Yield normalized-width, non-empty records while enforcing row limits."""

    column_count = len(columns)
    row_count = 0

    for row_number, record in enumerate(records, start=2):
        values = list(record)

        # Ignore extra trailing empty spreadsheet cells.
        if len(values) > column_count:
            if any(not _is_null(value) for value in values[column_count:]):
                raise DatasetParseError(f"Row {row_number} contains more values than the header.")

            values = values[:column_count]

        # Missing trailing values are treated as null.
        values.extend([None] * (column_count - len(values)))

        # Ignore completely empty records.
        if all(_is_null(value) for value in values):
            continue

        row_count += 1

        if row_count > max_rows:
            raise DatasetParseError(f"The dataset exceeds the maximum of {max_rows} rows.")

        yield values


def _iter_records_as_dicts(
    raw_headers: Sequence[object],
    records: Iterable[Sequence[object]],
    *,
    max_rows: int,
    max_columns: int,
) -> Iterator[dict[str, object]]:
    """Yield one validated record at a time using normalized column names."""

    columns = _prepare_columns(raw_headers, max_columns)

    for values in _iter_validated_records(
        records,
        columns,
        max_rows=max_rows,
    ):
        yield {column.normalized_name: value for column, value in zip(columns, values, strict=True)}


def _profile_records(
    raw_headers: Sequence[object],
    records: Iterable[Sequence[object]],
    *,
    max_rows: int,
    max_columns: int,
    distinct_limit: int,
    max_total_distinct_values: int,
) -> DatasetProfile:
    """Profile rows without loading the complete dataset into memory."""

    columns = _prepare_columns(raw_headers, max_columns)
    column_count = len(columns)
    row_count = 0
    total_distinct_values = 0

    for values in _iter_validated_records(
        records,
        columns,
        max_rows=max_rows,
    ):
        row_count += 1

        for column, value in zip(columns, values, strict=True):
            if _is_null(value):
                column.null_count += 1
                continue

            value_type = _infer_value_type(value)

            column.inferred_type = _merge_types(
                column.inferred_type,
                value_type,
            )

            if column.distinct_values is not None:
                distinct_key = hashlib.sha256(f"{type(value).__name__}:{value!s}".encode()).digest()

                if distinct_key not in column.distinct_values:
                    if (
                        len(column.distinct_values) >= distinct_limit
                        or total_distinct_values >= max_total_distinct_values
                    ):
                        total_distinct_values -= len(column.distinct_values)
                        column.distinct_values = None
                    else:
                        column.distinct_values.add(distinct_key)
                        total_distinct_values += 1

    if row_count == 0:
        raise DatasetParseError("The dataset must contain at least one non-empty data row.")

    parsed_columns = tuple(
        ParsedColumn(
            ordinal_position=position,
            column_name=column.name,
            normalized_name=column.normalized_name,
            inferred_type=column.inferred_type or "unknown",
            null_count=column.null_count,
            distinct_count=(
                len(column.distinct_values) if column.distinct_values is not None else None
            ),
        )
        for position, column in enumerate(columns)
    )

    return DatasetProfile(
        row_count=row_count,
        column_count=column_count,
        columns=parsed_columns,
    )


def _profile_csv(
    path: Path,
    *,
    max_rows: int,
    max_columns: int,
    distinct_limit: int,
    max_total_distinct_values: int,
) -> DatasetProfile:
    """Read and profile a CSV file incrementally."""

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        sample = file.read(8192)

        if not sample.strip():
            raise DatasetParseError("The uploaded CSV file is empty.")

        file.seek(0)

        try:
            dialect = csv.Sniffer().sniff(
                sample,
                delimiters=",;\t|",
            )
        except csv.Error:
            dialect = csv.excel

        reader = csv.reader(
            file,
            dialect,
            strict=True,
        )

        headers = next(reader, None)

        if headers is None:
            raise DatasetParseError("The CSV file does not contain a header row.")

        return _profile_records(
            headers,
            reader,
            max_rows=max_rows,
            max_columns=max_columns,
            distinct_limit=distinct_limit,
            max_total_distinct_values=max_total_distinct_values,
        )


def _iter_csv_records(
    path: Path,
    *,
    max_rows: int,
    max_columns: int,
) -> Iterator[dict[str, object]]:
    """Stream validated CSV records."""

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            sample = file.read(8192)

            if not sample.strip():
                raise DatasetParseError("The uploaded CSV file is empty.")

            file.seek(0)

            try:
                dialect = csv.Sniffer().sniff(
                    sample,
                    delimiters=",;\t|",
                )
            except csv.Error:
                dialect = csv.excel

            reader = csv.reader(file, dialect, strict=True)
            headers = next(reader, None)

            if headers is None:
                raise DatasetParseError("The CSV file does not contain a header row.")

            yield from _iter_records_as_dicts(
                headers,
                reader,
                max_rows=max_rows,
                max_columns=max_columns,
            )

    except csv.Error as exc:
        raise DatasetParseError("The CSV file contains malformed records.") from exc
    except UnicodeDecodeError as exc:
        raise DatasetParseError("The CSV file contains invalid UTF-8 text.") from exc


def _validate_xlsx_archive(
    path: Path,
    max_uncompressed_bytes: int,
) -> None:
    """Validate XLSX archive structure and limit decompressed content."""

    if not is_zipfile(path):
        raise DatasetParseError("The uploaded file is not a valid XLSX workbook.")

    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()

            if len(entries) > MAX_XLSX_ZIP_ENTRIES:
                raise DatasetParseError("The XLSX workbook contains too many archive entries.")

            names = [entry.filename for entry in entries]

            if len(names) != len(set(names)):
                raise DatasetParseError("The XLSX workbook contains duplicate archive entries.")

            if not REQUIRED_XLSX_MEMBERS.issubset(names):
                raise DatasetParseError("The uploaded ZIP archive is not a valid XLSX workbook.")

            if not any(
                name.startswith("xl/worksheets/") and name.endswith(".xml") for name in names
            ):
                raise DatasetParseError("The XLSX workbook does not contain a worksheet.")

            total_uncompressed_bytes = 0

            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise DatasetParseError("Encrypted XLSX workbooks are not supported.")

                total_uncompressed_bytes += entry.file_size

                if total_uncompressed_bytes > max_uncompressed_bytes:
                    raise DatasetParseError(
                        "The XLSX workbook exceeds the maximum allowed uncompressed size."
                    )

    except BadZipFile as exc:
        raise DatasetParseError("The uploaded file is not a valid XLSX workbook.") from exc


def _iter_xlsx_values(
    records: Iterable[Sequence[object]],
) -> Iterator[list[object]]:
    """Preserve date-only versus datetime Excel cell semantics."""

    for row in records:
        values = []

        for cell in row:
            value = cell.value

            if isinstance(value, datetime) and cell.is_date:
                number_format = re.sub(
                    r'"[^"]*"|\\.',
                    "",
                    cell.number_format or "",
                )

                has_time_component = bool(
                    re.search(r"[hHsS]", number_format)
                    or re.search(r"(?i)AM/PM|A/P", number_format)
                )

                if not has_time_component:
                    value = value.date()

            values.append(value)

        yield values


def _profile_xlsx(
    path: Path,
    *,
    max_rows: int,
    max_columns: int,
    distinct_limit: int,
    max_uncompressed_bytes: int,
    max_total_distinct_values: int,
) -> DatasetProfile:
    """Read and profile the first worksheet in an XLSX workbook."""

    _validate_xlsx_archive(
        path,
        max_uncompressed_bytes,
    )

    with path.open("rb") as source:
        workbook = load_workbook(
            source,
            read_only=True,
            data_only=True,
        )

        try:
            if not workbook.worksheets:
                raise DatasetParseError("The Excel workbook does not contain a worksheet.")

            worksheet = workbook.worksheets[0]
            if worksheet.max_column is not None and worksheet.max_column > max_columns:
                raise DatasetParseError(
                    f"The Excel worksheet exceeds the maximum of {max_columns} columns."
                )

            if worksheet.max_row is not None and worksheet.max_row > max_rows + 1:
                raise DatasetParseError(
                    f"The Excel worksheet exceeds the maximum of {max_rows} data rows."
                )
            records = worksheet.iter_rows()

            header_cells = next(records, None)

            if header_cells is None:
                raise DatasetParseError("The Excel worksheet does not contain column headers.")

            headers = [cell.value for cell in header_cells]

            return _profile_records(
                headers,
                _iter_xlsx_values(records),
                max_rows=max_rows,
                max_columns=max_columns,
                distinct_limit=distinct_limit,
                max_total_distinct_values=max_total_distinct_values,
            )

        finally:
            workbook.close()


def _iter_xlsx_records(
    path: Path,
    *,
    max_rows: int,
    max_columns: int,
    max_xlsx_uncompressed_bytes: int,
) -> Iterator[dict[str, object]]:
    """Stream validated records from the first worksheet of an XLSX workbook."""

    _validate_xlsx_archive(
        path,
        max_xlsx_uncompressed_bytes,
    )

    with path.open("rb") as source:
        workbook = load_workbook(
            source,
            read_only=True,
            data_only=True,
        )

        try:
            if not workbook.worksheets:
                raise DatasetParseError("The Excel workbook does not contain a worksheet.")

            worksheet = workbook.worksheets[0]

            if worksheet.max_column is not None and worksheet.max_column > max_columns:
                raise DatasetParseError(
                    f"The Excel worksheet exceeds the maximum of {max_columns} columns."
                )

            if worksheet.max_row is not None and worksheet.max_row > max_rows + 1:
                raise DatasetParseError(
                    f"The Excel worksheet exceeds the maximum of {max_rows} data rows."
                )

            records = worksheet.iter_rows()
            header_cells = next(records, None)

            if header_cells is None:
                raise DatasetParseError("The Excel worksheet does not contain column headers.")

            headers = [cell.value for cell in header_cells]

            yield from _iter_records_as_dicts(
                headers,
                _iter_xlsx_values(records),
                max_rows=max_rows,
                max_columns=max_columns,
            )

        finally:
            workbook.close()


def profile_dataset_file(
    path: Path,
    file_format: Literal["csv", "xlsx"],
    *,
    max_rows: int = MAX_DATASET_ROWS,
    max_columns: int = MAX_DATASET_COLUMNS,
    distinct_limit: int = MAX_DISTINCT_VALUES_PER_COLUMN,
    max_xlsx_uncompressed_bytes: int = MAX_XLSX_UNCOMPRESSED_BYTES,
    max_total_distinct_values: int = MAX_TOTAL_DISTINCT_VALUES,
) -> DatasetProfile:
    """Validate, parse and infer schema for an uploaded dataset file."""

    if not path.is_file():
        raise DatasetParseError("The dataset file does not exist.")

    if (
        max_rows < 1
        or max_columns < 1
        or distinct_limit < 1
        or max_total_distinct_values < 1
        or max_xlsx_uncompressed_bytes < 1
    ):
        raise ValueError("Parser limits must be positive integers.")

    try:
        if file_format == "csv":
            return _profile_csv(
                path,
                max_rows=max_rows,
                max_columns=max_columns,
                distinct_limit=distinct_limit,
                max_total_distinct_values=max_total_distinct_values,
            )

        if file_format == "xlsx":
            return _profile_xlsx(
                path,
                max_rows=max_rows,
                max_columns=max_columns,
                distinct_limit=distinct_limit,
                max_uncompressed_bytes=max_xlsx_uncompressed_bytes,
                max_total_distinct_values=max_total_distinct_values,
            )

        raise DatasetParseError("Unsupported dataset format.")

    except DatasetParseError:
        raise

    except (
        csv.Error,
        UnicodeDecodeError,
        OSError,
        ValueError,
        InvalidFileException,
    ) as exc:
        raise DatasetParseError("Unable to parse the uploaded dataset file.") from exc


def iter_dataset_records(
    path: Path,
    file_format: Literal["csv", "xlsx"],
    *,
    max_rows: int = MAX_DATASET_ROWS,
    max_columns: int = MAX_DATASET_COLUMNS,
    max_xlsx_uncompressed_bytes: int = MAX_XLSX_UNCOMPRESSED_BYTES,
) -> Iterator[dict[str, object]]:
    """Iterate through validated dataset records without loading them all."""

    if not path.is_file():
        raise DatasetParseError("The dataset file does not exist.")

    if max_rows < 1 or max_columns < 1 or max_xlsx_uncompressed_bytes < 1:
        raise ValueError("Parser limits must be positive integers.")

    try:
        if file_format == "csv":
            yield from _iter_csv_records(
                path,
                max_rows=max_rows,
                max_columns=max_columns,
            )
            return

        if file_format == "xlsx":
            yield from _iter_xlsx_records(
                path,
                max_rows=max_rows,
                max_columns=max_columns,
                max_xlsx_uncompressed_bytes=max_xlsx_uncompressed_bytes,
            )
            return

        raise DatasetParseError("Unsupported dataset format.")

    except DatasetParseError:
        raise

    except (
        BadZipFile,
        csv.Error,
        UnicodeDecodeError,
        OSError,
        ValueError,
        InvalidFileException,
    ) as exc:
        raise DatasetParseError("Unable to parse the uploaded dataset file.") from exc
