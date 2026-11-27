from datetime import date, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

from market_intelligence.ingestion.dataset_parser import (
    DatasetParseError,
    iter_dataset_records,
    profile_dataset_file,
)


def test_profile_csv_infers_column_types_and_statistics(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sales.csv"

    path.write_text(
        "order_id,revenue,active,order_date,region\n"
        "001,12.5,true,2025-01-02,West\n"
        "002,,false,2025-01-03,East\n"
        "003,8,true,2025-01-04,West\n",
        encoding="utf-8",
    )

    profile = profile_dataset_file(path, "csv")

    assert profile.row_count == 3
    assert profile.column_count == 5

    columns = {column.normalized_name: column for column in profile.columns}

    assert columns["order_id"].inferred_type == "string"
    assert columns["revenue"].inferred_type == "number"
    assert columns["active"].inferred_type == "boolean"
    assert columns["order_date"].inferred_type == "date"
    assert columns["region"].inferred_type == "string"

    assert columns["revenue"].null_count == 1
    assert columns["region"].distinct_count == 2
    assert columns["order_id"].distinct_count == 3


def test_profile_csv_detects_semicolon_delimiter(
    tmp_path: Path,
) -> None:
    path = tmp_path / "semicolon.csv"

    path.write_text(
        "product;quantity\nLaptop;2\nKeyboard;5\n",
        encoding="utf-8",
    )

    profile = profile_dataset_file(path, "csv")

    assert profile.column_count == 2
    assert profile.row_count == 2


def test_profile_csv_handles_missing_trailing_values(
    tmp_path: Path,
) -> None:
    path = tmp_path / "missing.csv"

    path.write_text(
        "name,quantity\nLaptop,5\nKeyboard\n",
        encoding="utf-8",
    )

    profile = profile_dataset_file(path, "csv")

    assert profile.row_count == 2
    assert profile.columns[1].null_count == 1


def test_profile_csv_rejects_duplicate_normalized_headers(
    tmp_path: Path,
) -> None:
    path = tmp_path / "duplicate.csv"

    path.write_text(
        "Order ID,order-id\n1,2\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="Duplicate column name",
    ):
        profile_dataset_file(path, "csv")


def test_profile_csv_rejects_extra_values(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid.csv"

    path.write_text(
        "name,quantity\nLaptop,5,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="more values than the header",
    ):
        profile_dataset_file(path, "csv")


def test_profile_csv_rejects_empty_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")

    with pytest.raises(
        DatasetParseError,
        match="empty",
    ):
        profile_dataset_file(path, "csv")


def test_profile_csv_enforces_row_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "large.csv"

    path.write_text(
        "name\nLaptop\nKeyboard\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="maximum of 1 rows",
    ):
        profile_dataset_file(
            path,
            "csv",
            max_rows=1,
        )


def test_profile_xlsx_reads_first_worksheet(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sales.xlsx"

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sales"

    worksheet.append(["Product", "Quantity", "Order Date"])
    worksheet.append(["Laptop", 2, date(2025, 1, 1)])
    worksheet.append(["Keyboard", 5, date(2025, 1, 2)])

    workbook.create_sheet("Ignored")
    workbook.save(path)

    profile = profile_dataset_file(path, "xlsx")

    assert profile.row_count == 2
    assert profile.column_count == 3

    columns = {column.normalized_name: column for column in profile.columns}

    assert columns["product"].inferred_type == "string"
    assert columns["quantity"].inferred_type == "integer"
    assert columns["order_date"].inferred_type == "date"


def test_profile_xlsx_distinguishes_date_and_datetime(
    tmp_path: Path,
) -> None:
    path = tmp_path / "date_types.xlsx"

    workbook = Workbook()
    worksheet = workbook.active

    worksheet.append(["Order Date", "Order Timestamp"])

    worksheet.append(
        [
            date(2025, 1, 1),
            datetime(2025, 1, 1, 14, 30, 45),
        ]
    )

    worksheet["B2"].number_format = "yyyy-mm-dd hh:mm:ss"

    workbook.save(path)

    profile = profile_dataset_file(path, "xlsx")

    columns = {column.normalized_name: column for column in profile.columns}

    assert columns["order_date"].inferred_type == "date"
    assert columns["order_timestamp"].inferred_type == "datetime"


def test_profile_xlsx_rejects_invalid_workbook(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid.xlsx"
    path.write_text("not an Excel workbook", encoding="utf-8")

    with pytest.raises(
        DatasetParseError,
        match="valid XLSX",
    ):
        profile_dataset_file(path, "xlsx")


def test_distinct_count_becomes_unknown_after_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "distinct.csv"

    path.write_text(
        "identifier\nA\nB\nC\n",
        encoding="utf-8",
    )

    profile = profile_dataset_file(
        path,
        "csv",
        distinct_limit=2,
    )

    assert profile.columns[0].distinct_count is None


def test_profile_xlsx_rejects_non_excel_zip(
    tmp_path: Path,
) -> None:
    path = tmp_path / "not_excel.xlsx"

    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("document.txt", "This is not an Excel workbook.")

    with pytest.raises(
        DatasetParseError,
        match="valid XLSX",
    ):
        profile_dataset_file(path, "xlsx")


def test_profile_xlsx_enforces_uncompressed_size_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "large_archive.xlsx"

    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "x" * 1000)
        archive.writestr("xl/workbook.xml", "x" * 1000)
        archive.writestr("xl/_rels/workbook.xml.rels", "x" * 1000)
        archive.writestr("xl/worksheets/sheet1.xml", "x" * 1000)

    with pytest.raises(
        DatasetParseError,
        match="uncompressed size",
    ):
        profile_dataset_file(
            path,
            "xlsx",
            max_xlsx_uncompressed_bytes=100,
        )


def test_profile_xlsx_enforces_row_limit_from_dimensions(
    tmp_path: Path,
) -> None:
    path = tmp_path / "too_many_rows.xlsx"

    workbook = Workbook()
    worksheet = workbook.active

    worksheet.append(["Product"])
    worksheet.append(["Laptop"])
    worksheet.append(["Keyboard"])

    workbook.save(path)

    with pytest.raises(
        DatasetParseError,
        match="maximum of 1 data rows",
    ):
        profile_dataset_file(
            path,
            "xlsx",
            max_rows=1,
        )


def test_profile_csv_rejects_unclosed_quotes(
    tmp_path: Path,
) -> None:
    path = tmp_path / "malformed.csv"

    path.write_text(
        'name,quantity\n"Laptop,5\n',
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="Unable to parse",
    ):
        profile_dataset_file(path, "csv")


def test_profile_csv_enforces_dataset_wide_distinct_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "aggregate_distinct.csv"

    path.write_text(
        "product,region\nLaptop,West\nKeyboard,East\n",
        encoding="utf-8",
    )

    profile = profile_dataset_file(
        path,
        "csv",
        max_total_distinct_values=2,
    )

    columns = {column.normalized_name: column for column in profile.columns}

    # The first column exhausts its retained-value budget.
    assert columns["product"].distinct_count is None

    # The second column can still retain its exact count.
    assert columns["region"].distinct_count == 2


def test_iter_csv_returns_normalized_records_and_handles_empty_values(
    tmp_path: Path,
) -> None:
    path = tmp_path / "streaming.csv"

    path.write_text(
        "Product Name,Units Sold,Region\nLaptop,5,West\n\nKeyboard\nMouse,3,East,\n,,\n",
        encoding="utf-8",
    )

    records = list(iter_dataset_records(path, "csv"))

    assert records == [
        {
            "product_name": "Laptop",
            "units_sold": "5",
            "region": "West",
        },
        {
            "product_name": "Keyboard",
            "units_sold": None,
            "region": None,
        },
        {
            "product_name": "Mouse",
            "units_sold": "3",
            "region": "East",
        },
    ]


def test_iter_csv_rejects_duplicate_normalized_headers(
    tmp_path: Path,
) -> None:
    path = tmp_path / "duplicate.csv"

    path.write_text(
        "Order ID,order-id\n1,2\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="Duplicate column name",
    ):
        list(iter_dataset_records(path, "csv"))


def test_iter_csv_rejects_extra_non_empty_values(
    tmp_path: Path,
) -> None:
    path = tmp_path / "extra_values.csv"

    path.write_text(
        "Product,Quantity\nLaptop,5,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="more values than the header",
    ):
        list(iter_dataset_records(path, "csv"))


def test_iter_csv_enforces_row_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "row_limit.csv"

    path.write_text(
        "Product,Quantity\nLaptop,5\nKeyboard,8\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="maximum of 1 rows",
    ):
        list(
            iter_dataset_records(
                path,
                "csv",
                max_rows=1,
            )
        )


def test_iter_csv_enforces_column_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "column_limit.csv"

    path.write_text(
        "Product,Quantity,Region\nLaptop,5,West\n",
        encoding="utf-8",
    )

    with pytest.raises(
        DatasetParseError,
        match="maximum of 2 columns",
    ):
        list(
            iter_dataset_records(
                path,
                "csv",
                max_columns=2,
            )
        )


def test_iter_xlsx_preserves_date_and_datetime_values(
    tmp_path: Path,
) -> None:
    path = tmp_path / "streaming_dates.xlsx"

    workbook = Workbook()
    worksheet = workbook.active

    worksheet.append(
        [
            "Product Name",
            "Quantity",
            "Order Date",
            "Order Timestamp",
        ]
    )

    worksheet.append(
        [
            "Laptop",
            5,
            date(2025, 1, 1),
            datetime(2025, 1, 1, 14, 30, 45),
        ]
    )

    worksheet["D2"].number_format = "yyyy-mm-dd hh:mm:ss"

    workbook.save(path)

    records = list(iter_dataset_records(path, "xlsx"))

    assert len(records) == 1

    record = records[0]

    assert record["product_name"] == "Laptop"
    assert record["quantity"] == 5
    assert record["order_date"] == date(2025, 1, 1)
    assert record["order_timestamp"] == datetime(2025, 1, 1, 14, 30, 45)


def test_iter_xlsx_enforces_row_limit(
    tmp_path: Path,
) -> None:
    path = tmp_path / "row_limit.xlsx"

    workbook = Workbook()
    worksheet = workbook.active

    worksheet.append(["Product"])
    worksheet.append(["Laptop"])
    worksheet.append(["Keyboard"])

    workbook.save(path)

    with pytest.raises(
        DatasetParseError,
        match="maximum of 1 data rows",
    ):
        list(
            iter_dataset_records(
                path,
                "xlsx",
                max_rows=1,
            )
        )
