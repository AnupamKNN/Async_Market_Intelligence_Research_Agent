import hashlib
import os
import stat
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import UploadFile

from market_intelligence.core.config import Settings
from market_intelligence.services import dataset_ingestion
from market_intelligence.services.dataset_ingestion import (
    DatasetIntegrityError,
    DatasetUploadError,
    remove_stored_dataset_file,
    resolve_registered_dataset_file,
    store_dataset_upload,
)


def create_upload(
    filename: str,
    content: bytes,
) -> UploadFile:
    return UploadFile(
        filename=filename,
        file=BytesIO(content),
    )


def create_settings(
    storage_dir: Path,
    max_upload_bytes: int = 50 * 1024 * 1024,
) -> Settings:
    return Settings(
        dataset_storage_dir=storage_dir,
        dataset_max_upload_bytes=max_upload_bytes,
    )


@pytest.mark.asyncio
async def test_store_valid_csv_upload(
    tmp_path: Path,
) -> None:
    user_id = uuid4()
    content = b"product,quantity\nLaptop,5\nKeyboard,10\n"

    result = await store_dataset_upload(
        create_upload("sales.csv", content),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    stored_path = tmp_path / result.storage_key

    assert result.user_id == user_id
    assert result.original_filename == "sales.csv"
    assert result.file_format == "csv"
    assert result.mime_type == "text/csv"
    assert result.file_size_bytes == len(content)
    assert result.checksum_sha256 == hashlib.sha256(content).hexdigest()

    assert stored_path.is_file()
    assert stored_path.read_bytes() == content

    assert result.profile.row_count == 2
    assert result.profile.column_count == 2


@pytest.mark.asyncio
async def test_store_valid_xlsx_upload(
    tmp_path: Path,
) -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["Product", "Quantity"])
    worksheet.append(["Laptop", 5])

    buffer = BytesIO()
    workbook.save(buffer)
    content = buffer.getvalue()

    user_id = uuid4()

    result = await store_dataset_upload(
        create_upload("sales.xlsx", content),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    assert result.file_format == "xlsx"
    assert result.profile.row_count == 1
    assert result.profile.column_count == 2
    assert (tmp_path / result.storage_key).is_file()


@pytest.mark.asyncio
async def test_reject_unsupported_file_extension(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        DatasetUploadError,
        match="Unsupported file format",
    ):
        await store_dataset_upload(
            create_upload("sales.txt", b"some data"),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*"))


@pytest.mark.asyncio
async def test_reject_upload_exceeding_size_limit(
    tmp_path: Path,
) -> None:
    settings = create_settings(
        tmp_path,
        max_upload_bytes=10,
    )

    with pytest.raises(
        DatasetUploadError,
        match="exceeds the maximum",
    ):
        await store_dataset_upload(
            create_upload(
                "sales.csv",
                b"product,quantity\nLaptop,5\n",
            ),
            user_id=uuid4(),
            settings=settings,
        )

    assert not list(tmp_path.rglob("*.csv"))
    assert not list(tmp_path.rglob("*.part"))


@pytest.mark.asyncio
async def test_reject_empty_file(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        DatasetUploadError,
        match="empty",
    ):
        await store_dataset_upload(
            create_upload("empty.csv", b""),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )


@pytest.mark.asyncio
async def test_reject_invalid_csv_and_remove_temporary_file(
    tmp_path: Path,
) -> None:
    content = b"Order ID,order-id\n1,2\n"

    with pytest.raises(
        DatasetUploadError,
        match="Duplicate column name",
    ):
        await store_dataset_upload(
            create_upload("invalid.csv", content),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.csv"))


@pytest.mark.asyncio
async def test_filename_path_components_are_removed(
    tmp_path: Path,
) -> None:
    result = await store_dataset_upload(
        create_upload("../private/sales.csv", b"name\nLaptop\n"),
        user_id=uuid4(),
        settings=create_settings(tmp_path),
    )

    assert result.original_filename == "sales.csv"
    assert (tmp_path / result.storage_key).is_file()


@pytest.mark.asyncio
async def test_storage_keys_are_isolated_by_user(
    tmp_path: Path,
) -> None:
    content = b"name\nLaptop\n"
    settings = create_settings(tmp_path)

    first_user = uuid4()
    second_user = uuid4()

    first = await store_dataset_upload(
        create_upload("sales.csv", content),
        user_id=first_user,
        settings=settings,
    )

    second = await store_dataset_upload(
        create_upload("sales.csv", content),
        user_id=second_user,
        settings=settings,
    )

    assert first.storage_key != second.storage_key
    assert first.storage_key.startswith(str(first_user))
    assert second.storage_key.startswith(str(second_user))


def test_remove_stored_dataset_file(
    tmp_path: Path,
) -> None:
    settings = create_settings(tmp_path)
    user_id = uuid4()

    directory = tmp_path / str(user_id)
    directory.mkdir(parents=True)

    dataset_file = directory / "dataset.csv"
    dataset_file.write_text("name\nLaptop\n", encoding="utf-8")

    remove_stored_dataset_file(
        f"{user_id}/dataset.csv",
        settings=settings,
    )

    assert not dataset_file.exists()


def test_remove_rejects_path_traversal(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="Invalid dataset storage key"):
        remove_stored_dataset_file(
            "../outside.csv",
            settings=create_settings(tmp_path),
        )


@pytest.mark.asyncio
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions only")
async def test_uploaded_dataset_uses_restricted_permissions(
    tmp_path: Path,
) -> None:
    user_id = uuid4()

    result = await store_dataset_upload(
        create_upload("sales.csv", b"product,quantity\nLaptop,5\n"),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    storage_root = tmp_path
    user_directory = storage_root / str(user_id)
    stored_file = storage_root / result.storage_key

    assert stat.S_IMODE(storage_root.stat().st_mode) == 0o700
    assert stat.S_IMODE(user_directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(stored_file.stat().st_mode) == 0o600


@pytest.mark.asyncio
async def test_storage_failure_removes_temporary_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("Simulated disk failure.")

    monkeypatch.setattr(
        dataset_ingestion.os,
        "replace",
        fail_replace,
    )

    with pytest.raises(
        DatasetUploadError,
        match="Unable to store",
    ):
        await store_dataset_upload(
            create_upload("sales.csv", b"product,quantity\nLaptop,5\n"),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.csv"))


@pytest.mark.asyncio
async def test_ingest_dataset_upload_registers_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    captured = {}
    pool = object()

    async def fake_create_dataset_record(
        requested_pool,
        **kwargs,
    ):
        assert requested_pool is pool
        captured.update(kwargs)

        return {
            "id": kwargs["dataset_id"],
            "status": "ready",
        }

    monkeypatch.setattr(
        dataset_ingestion,
        "create_dataset_record",
        fake_create_dataset_record,
    )

    result = await dataset_ingestion.ingest_dataset_upload(
        create_upload(
            "sales.csv",
            b"product,quantity\nLaptop,5\n",
        ),
        pool=pool,
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    assert result.database_record["id"] == result.stored_file.dataset_id
    assert result.database_record["status"] == "ready"

    assert captured["user_id"] == user_id
    assert captured["name"] == "sales"
    assert captured["original_filename"] == "sales.csv"
    assert captured["file_format"] == "csv"

    assert (tmp_path / result.stored_file.storage_key).is_file()


@pytest.mark.asyncio
async def test_ingest_dataset_upload_removes_file_on_database_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_create_dataset_record(pool, **kwargs):
        raise RuntimeError("Simulated database failure.")

    monkeypatch.setattr(
        dataset_ingestion,
        "create_dataset_record",
        fail_create_dataset_record,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated database failure",
    ):
        await dataset_ingestion.ingest_dataset_upload(
            create_upload(
                "sales.csv",
                b"product,quantity\nLaptop,5\n",
            ),
            pool=object(),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.csv"))
    assert not list(tmp_path.rglob("*.part"))


@pytest.mark.asyncio
async def test_resolve_registered_dataset_file_verifies_metadata(
    tmp_path: Path,
) -> None:
    user_id = uuid4()
    settings = create_settings(tmp_path)
    content = b"Product,Quantity\nLaptop,5\n"

    stored = await store_dataset_upload(
        create_upload("sales.csv", content),
        user_id=user_id,
        settings=settings,
    )

    record = {
        "user_id": stored.user_id,
        "storage_key": stored.storage_key,
        "file_format": stored.file_format,
        "file_size_bytes": stored.file_size_bytes,
        "checksum_sha256": stored.checksum_sha256,
    }

    resolved_path = await resolve_registered_dataset_file(
        record,
        expected_user_id=user_id,
        settings=settings,
    )

    assert resolved_path == (tmp_path / stored.storage_key).resolve()
    assert resolved_path.read_bytes() == content


@pytest.mark.asyncio
async def test_resolve_registered_dataset_file_rejects_wrong_owner(
    tmp_path: Path,
) -> None:
    user_id = uuid4()
    settings = create_settings(tmp_path)

    stored = await store_dataset_upload(
        create_upload("sales.csv", b"Product,Quantity\nLaptop,5\n"),
        user_id=user_id,
        settings=settings,
    )

    record = {
        "user_id": stored.user_id,
        "storage_key": stored.storage_key,
        "file_format": stored.file_format,
        "file_size_bytes": stored.file_size_bytes,
        "checksum_sha256": stored.checksum_sha256,
    }

    with pytest.raises(DatasetIntegrityError, match="ownership"):
        await resolve_registered_dataset_file(
            record,
            expected_user_id=uuid4(),
            settings=settings,
        )


@pytest.mark.asyncio
async def test_resolve_registered_dataset_file_rejects_checksum_mismatch(
    tmp_path: Path,
) -> None:
    user_id = uuid4()
    settings = create_settings(tmp_path)

    stored = await store_dataset_upload(
        create_upload("sales.csv", b"Product,Quantity\nLaptop,5\n"),
        user_id=user_id,
        settings=settings,
    )

    stored_path = tmp_path / stored.storage_key
    stored_path.write_bytes(b"Product,Quantity\nTablet,5\n")

    record = {
        "user_id": stored.user_id,
        "storage_key": stored.storage_key,
        "file_format": stored.file_format,
        "file_size_bytes": stored.file_size_bytes,
        "checksum_sha256": stored.checksum_sha256,
    }

    with pytest.raises(DatasetIntegrityError, match="checksum"):
        await resolve_registered_dataset_file(
            record,
            expected_user_id=user_id,
            settings=settings,
        )
