"""Safe file storage and validation for uploaded datasets."""

import asyncio
import hashlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import asyncpg
from fastapi import UploadFile

from market_intelligence.core.config import Settings
from market_intelligence.db.repositories.datasets import create_dataset_record
from market_intelligence.ingestion.dataset_parser import (
    DatasetParseError,
    DatasetProfile,
    profile_dataset_file,
)


CHUNK_SIZE = 1024 * 1024

MIME_TYPES = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

logger = logging.getLogger(__name__)


class DatasetUploadError(ValueError):
    """Raised when an uploaded dataset is invalid or exceeds its limits."""


class DatasetTooLargeError(DatasetUploadError):
    """Raised when an upload exceeds the configured file-size limit."""


@dataclass(frozen=True, slots=True)
class StoredDatasetFile:
    dataset_id: UUID
    user_id: UUID
    storage_key: str
    original_filename: str
    file_format: Literal["csv", "xlsx"]
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    profile: DatasetProfile


@dataclass(frozen=True, slots=True)
class RegisteredDatasetUpload:
    stored_file: StoredDatasetFile
    database_record: asyncpg.Record


def _get_original_filename(filename: str | None) -> str:
    """Remove directory components from an untrusted upload filename."""

    if not filename:
        raise DatasetUploadError("A filename is required.")

    safe_name = filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()

    if not safe_name or len(safe_name) > 255:
        raise DatasetUploadError("The uploaded filename is invalid.")

    return safe_name


def _resolve_storage_path(
    settings: Settings,
    storage_key: str,
) -> Path:
    """Resolve a relative storage key without allowing path traversal."""

    relative_path = Path(storage_key)

    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError("Invalid dataset storage key.")

    storage_root = settings.dataset_storage_dir.expanduser().resolve()
    resolved_path = (storage_root / relative_path).resolve()

    if not resolved_path.is_relative_to(storage_root):
        raise ValueError("Dataset storage path escapes the configured directory.")

    return resolved_path


async def store_dataset_upload(
    upload: UploadFile,
    *,
    user_id: UUID,
    settings: Settings,
) -> StoredDatasetFile:
    """Stream, validate, profile and atomically store an uploaded dataset."""

    original_filename = _get_original_filename(upload.filename)
    suffix = Path(original_filename).suffix.casefold()

    format_by_extension = {
        ".csv": "csv",
        ".xlsx": "xlsx",
    }

    file_format = format_by_extension.get(suffix)

    if file_format is None:
        raise DatasetUploadError("Unsupported file format. Upload a CSV or XLSX file.")

    dataset_id = uuid4()

    storage_root = settings.dataset_storage_dir.expanduser().resolve()
    storage_root.mkdir(parents=True, exist_ok=True)

    user_directory = storage_root / str(user_id)
    user_directory.mkdir(mode=0o700, exist_ok=True)

    if os.name == "posix":
        os.chmod(storage_root, 0o700)
        os.chmod(user_directory, 0o700)

    temporary_path = user_directory / f".{dataset_id.hex}.part"
    final_path = user_directory / f"{dataset_id.hex}{suffix}"

    storage_key = f"{user_id}/{dataset_id.hex}{suffix}"

    checksum = hashlib.sha256()
    file_size = 0

    try:
        await upload.seek(0)

        file_descriptor = os.open(
            temporary_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )

        with os.fdopen(file_descriptor, "wb") as destination:
            while chunk := await upload.read(CHUNK_SIZE):
                file_size += len(chunk)

                if file_size > settings.dataset_max_upload_bytes:
                    raise DatasetTooLargeError(
                        "The uploaded file exceeds the maximum allowed size "
                        f"of {settings.dataset_max_upload_bytes} bytes."
                    )

                checksum.update(chunk)
                destination.write(chunk)

            destination.flush()
            os.fsync(destination.fileno())

        if file_size == 0:
            raise DatasetUploadError("The uploaded file is empty.")

        try:
            profile = await asyncio.to_thread(
                profile_dataset_file,
                temporary_path,
                file_format,
            )
        except DatasetParseError as exc:
            raise DatasetUploadError(str(exc)) from exc

        try:
            os.replace(temporary_path, final_path)
        except OSError as exc:
            raise DatasetUploadError("Unable to store the uploaded dataset.") from exc

        return StoredDatasetFile(
            dataset_id=dataset_id,
            user_id=user_id,
            storage_key=storage_key,
            original_filename=original_filename,
            file_format=file_format,
            mime_type=MIME_TYPES[file_format],
            file_size_bytes=file_size,
            checksum_sha256=checksum.hexdigest(),
            profile=profile,
        )

    finally:
        # Remove incomplete or rejected uploads.
        temporary_path.unlink(missing_ok=True)


def remove_stored_dataset_file(
    storage_key: str,
    *,
    settings: Settings,
) -> None:
    """Remove a previously stored file using its validated storage key."""

    path = _resolve_storage_path(settings, storage_key)
    path.unlink(missing_ok=True)


async def ingest_dataset_upload(
    upload: UploadFile,
    *,
    pool: asyncpg.Pool,
    user_id: UUID,
    settings: Settings,
    name: str | None = None,
) -> RegisteredDatasetUpload:
    """Store an uploaded file and register its metadata transactionally."""

    original_filename = _get_original_filename(upload.filename)

    dataset_name = Path(original_filename).stem if name is None else name.strip()

    if not dataset_name:
        raise DatasetUploadError("Dataset name cannot be empty.")

    if len(dataset_name) > 120:
        raise DatasetUploadError("Dataset name cannot exceed 120 characters.")

    stored_file = await store_dataset_upload(
        upload,
        user_id=user_id,
        settings=settings,
    )

    try:
        database_record = await create_dataset_record(
            pool,
            dataset_id=stored_file.dataset_id,
            user_id=stored_file.user_id,
            name=dataset_name,
            original_filename=stored_file.original_filename,
            storage_key=stored_file.storage_key,
            file_format=stored_file.file_format,
            mime_type=stored_file.mime_type,
            file_size_bytes=stored_file.file_size_bytes,
            checksum_sha256=stored_file.checksum_sha256,
            profile=stored_file.profile,
        )

    except BaseException:
        try:
            remove_stored_dataset_file(
                stored_file.storage_key,
                settings=settings,
            )
        except Exception:
            logger.exception(
                "Failed to clean up dataset file after database registration "
                "failed. Dataset ID: %s",
                stored_file.dataset_id,
            )

        raise

    return RegisteredDatasetUpload(
        stored_file=stored_file,
        database_record=database_record,
    )
