"""Secure storage, validation and integrity checks for reference images."""

import asyncio
import hashlib
import logging
import os
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import asyncpg
from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from market_intelligence.core.config import Settings
from market_intelligence.db.repositories.reference_images import (
    create_reference_image_record,
)

CHUNK_SIZE: Final = 1024 * 1024

IMAGE_FORMATS: Final = {
    "PNG": {
        "mime_type": "image/png",
        "extension": ".png",
        "allowed_extensions": {".png"},
    },
    "JPEG": {
        "mime_type": "image/jpeg",
        "extension": ".jpg",
        "allowed_extensions": {".jpg", ".jpeg"},
    },
    "WEBP": {
        "mime_type": "image/webp",
        "extension": ".webp",
        "allowed_extensions": {".webp"},
    },
}

MIME_TO_FORMAT: Final = {
    details["mime_type"]: image_format
    for image_format, details in IMAGE_FORMATS.items()
}

logger = logging.getLogger(__name__)


class ReferenceImageUploadError(ValueError):
    """Raised when a reference image is invalid or cannot be stored."""


class ReferenceImageTooLargeError(ReferenceImageUploadError):
    """Raised when an image exceeds the configured size limit."""


class ReferenceImageIntegrityError(ReferenceImageUploadError):
    """Raised when a registered image fails integrity validation."""


@dataclass(frozen=True, slots=True)
class StoredReferenceImage:
    image_id: UUID
    user_id: UUID
    storage_key: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class _SanitizedImage:
    mime_type: str
    extension: str
    file_size_bytes: int
    checksum_sha256: str
    width: int
    height: int


def _get_original_filename(filename: str | None) -> str:
    """Remove untrusted directory components from an upload filename."""

    if not filename:
        raise ReferenceImageUploadError("A filename is required.")

    safe_name = filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()

    if not safe_name or len(safe_name) > 255:
        raise ReferenceImageUploadError("The uploaded filename is invalid.")

    return safe_name


def _resolve_storage_path(
    settings: Settings,
    storage_key: str,
) -> Path:
    """Resolve a relative storage key without allowing path traversal."""

    relative_path = Path(storage_key)

    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError("Invalid reference-image storage key.")

    storage_root = settings.reference_image_storage_dir.expanduser().resolve()
    resolved_path = (storage_root / relative_path).resolve()

    if not resolved_path.is_relative_to(storage_root):
        raise ValueError(
            "Reference-image storage path escapes the configured directory."
        )

    return resolved_path


def _calculate_sha256(path: Path) -> str:
    """Calculate SHA-256 without loading the entire file into memory."""

    checksum = hashlib.sha256()

    with path.open("rb") as source:
        while chunk := source.read(CHUNK_SIZE):
            checksum.update(chunk)

    return checksum.hexdigest()


def _sanitize_image_file(
    source_path: Path,
    destination_path: Path,
    *,
    expected_extension: str,
    settings: Settings,
) -> _SanitizedImage:
    """Validate and re-encode an image without retaining metadata."""

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            # First pass: inspect the actual image format and dimensions.
            with Image.open(source_path) as image:
                image_format = image.format

                if image_format not in IMAGE_FORMATS:
                    raise ReferenceImageUploadError(
                        "Unsupported image format. Upload PNG, JPEG or WebP."
                    )

                format_details = IMAGE_FORMATS[image_format]

                if expected_extension not in format_details["allowed_extensions"]:
                    raise ReferenceImageUploadError(
                        "The filename extension does not match the image format."
                    )

                width, height = image.size

                if width <= 0 or height <= 0:
                    raise ReferenceImageUploadError(
                        "The uploaded image has invalid dimensions."
                    )

                if width * height > settings.reference_image_max_pixels:
                    raise ReferenceImageUploadError(
                        "The image exceeds the maximum allowed pixel count "
                        f"of {settings.reference_image_max_pixels}."
                    )

                if getattr(image, "n_frames", 1) != 1:
                    raise ReferenceImageUploadError(
                        "Animated images are not supported."
                    )

                # Verify the encoded image structure.
                image.verify()

            # Second pass: fully decode and re-encode the image.
            with Image.open(source_path) as image:
                if image.format != image_format:
                    raise ReferenceImageUploadError(
                        "The image format changed during validation."
                    )

                image.load()

                normalized_image = ImageOps.exif_transpose(image)

                if image_format == "JPEG":
                    if normalized_image.mode not in {"RGB", "L"}:
                        normalized_image = normalized_image.convert("RGB")

                elif image_format == "WEBP":
                    if normalized_image.mode not in {"RGB", "RGBA"}:
                        normalized_image = normalized_image.convert("RGB")

                elif image_format == "PNG":
                    if normalized_image.mode == "P":
                        normalized_image = normalized_image.convert(
                            "RGBA"
                            if "transparency" in normalized_image.info
                            else "RGB"
                        )

                sanitized_width, sanitized_height = normalized_image.size

                if sanitized_width * sanitized_height > (
                    settings.reference_image_max_pixels
                ):
                    raise ReferenceImageUploadError(
                        "The normalized image exceeds the pixel limit."
                    )

                file_descriptor = os.open(
                    destination_path,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                )

                with os.fdopen(file_descriptor, "wb") as destination:
                    save_options: dict = {}

                    if image_format == "JPEG":
                        save_options = {
                            "quality": 95,
                            "optimize": True,
                            "progressive": True,
                            "exif": b"",
                        }

                    elif image_format == "PNG":
                        save_options = {
                            "optimize": True,
                        }

                    elif image_format == "WEBP":
                        save_options = {
                            "quality": 95,
                            "method": 4,
                            "exif": b"",
                            "xmp": b"",
                        }

                    normalized_image.save(
                        destination,
                        format=image_format,
                        **save_options,
                    )

                    destination.flush()
                    os.fsync(destination.fileno())

        file_size = destination_path.stat().st_size

        if file_size == 0:
            raise ReferenceImageUploadError(
                "The processed image is empty."
            )

        if file_size > settings.reference_image_max_upload_bytes:
            raise ReferenceImageTooLargeError(
                "The processed image exceeds the maximum allowed size "
                f"of {settings.reference_image_max_upload_bytes} bytes."
            )

        return _SanitizedImage(
            mime_type=IMAGE_FORMATS[image_format]["mime_type"],
            extension=IMAGE_FORMATS[image_format]["extension"],
            file_size_bytes=file_size,
            checksum_sha256=_calculate_sha256(destination_path),
            width=sanitized_width,
            height=sanitized_height,
        )

    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ReferenceImageUploadError(
            "The image dimensions are unsafe to process."
        ) from exc

    except UnidentifiedImageError as exc:
        raise ReferenceImageUploadError(
            "The uploaded file is not a valid image."
        ) from exc

    except (OSError, SyntaxError) as exc:
        raise ReferenceImageUploadError(
            "The uploaded image is corrupted or could not be processed."
        ) from exc


def _verify_registered_reference_image_file(
    image_record: asyncpg.Record | dict,
    *,
    expected_user_id: UUID,
    settings: Settings,
) -> Path:
    """Verify image ownership, storage location, size and checksum."""

    if image_record["user_id"] != expected_user_id:
        raise ReferenceImageIntegrityError(
            "Reference-image ownership validation failed."
        )

    mime_type = image_record["mime_type"]

    if mime_type not in MIME_TO_FORMAT:
        raise ReferenceImageIntegrityError(
            "The registered reference-image format is invalid."
        )

    try:
        path = _resolve_storage_path(
            settings,
            image_record["storage_key"],
        )
    except (ValueError, OSError) as exc:
        raise ReferenceImageIntegrityError(
            "The registered reference-image storage location is invalid."
        ) from exc

    try:
        if not path.is_file():
            raise ReferenceImageIntegrityError(
                "The stored reference image is missing."
            )

        expected_size = int(image_record["file_size_bytes"])
        actual_size = path.stat().st_size

        if actual_size != expected_size:
            raise ReferenceImageIntegrityError(
                "The stored reference-image size does not match its metadata."
            )

        expected_checksum = str(
            image_record["checksum_sha256"]
        ).strip().lower()

        if len(expected_checksum) != 64 or any(
            character not in "0123456789abcdef"
            for character in expected_checksum
        ):
            raise ReferenceImageIntegrityError(
                "The registered reference-image checksum is invalid."
            )

        if _calculate_sha256(path) != expected_checksum:
            raise ReferenceImageIntegrityError(
                "The stored reference-image checksum does not match its metadata."
            )

        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            with Image.open(path) as image:
                if image.format != MIME_TO_FORMAT[mime_type]:
                    raise ReferenceImageIntegrityError(
                        "The stored image format does not match its metadata."
                    )

                if image.size != (
                    int(image_record["width"]),
                    int(image_record["height"]),
                ):
                    raise ReferenceImageIntegrityError(
                        "The stored image dimensions do not match its metadata."
                    )

                if getattr(image, "n_frames", 1) != 1:
                    raise ReferenceImageIntegrityError(
                        "The stored image has an unsupported frame count."
                    )

    except ReferenceImageIntegrityError:
        raise

    except (
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ReferenceImageIntegrityError(
            "Unable to verify the registered reference image."
        ) from exc

    return path


async def resolve_registered_reference_image_file(
    image_record: asyncpg.Record | dict,
    *,
    expected_user_id: UUID,
    settings: Settings,
) -> Path:
    """Verify a registered image without blocking the event loop."""

    return await asyncio.to_thread(
        _verify_registered_reference_image_file,
        image_record,
        expected_user_id=expected_user_id,
        settings=settings,
    )


async def store_reference_image_upload(
    upload: UploadFile,
    *,
    user_id: UUID,
    settings: Settings,
) -> StoredReferenceImage:
    """Validate, sanitize and atomically store an uploaded reference image."""

    original_filename = _get_original_filename(upload.filename)
    original_extension = Path(original_filename).suffix.casefold()

    supported_extensions = {
        extension
        for details in IMAGE_FORMATS.values()
        for extension in details["allowed_extensions"]
    }

    if original_extension not in supported_extensions:
        raise ReferenceImageUploadError(
            "Unsupported image extension. Upload PNG, JPEG or WebP."
        )

    image_id = uuid4()

    storage_root = settings.reference_image_storage_dir.expanduser().resolve()
    storage_root.mkdir(parents=True, exist_ok=True)

    user_directory = storage_root / str(user_id)
    user_directory.mkdir(mode=0o700, exist_ok=True)

    if os.name == "posix":
        os.chmod(storage_root, 0o700)
        os.chmod(user_directory, 0o700)

    temporary_upload_path = user_directory / f".{image_id.hex}.upload.part"
    temporary_sanitized_path = user_directory / f".{image_id.hex}.sanitized.part"


    try:
        await upload.seek(0)

        file_descriptor = os.open(
            temporary_upload_path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )

        file_size = 0

        with os.fdopen(file_descriptor, "wb") as destination:
            while chunk := await upload.read(CHUNK_SIZE):
                file_size += len(chunk)

                if file_size > settings.reference_image_max_upload_bytes:
                    raise ReferenceImageTooLargeError(
                        "The uploaded image exceeds the maximum allowed size "
                        f"of {settings.reference_image_max_upload_bytes} bytes."
                    )

                destination.write(chunk)

            destination.flush()
            os.fsync(destination.fileno())

        if file_size == 0:
            raise ReferenceImageUploadError(
                "The uploaded image is empty."
            )

        sanitized = await asyncio.to_thread(
            _sanitize_image_file,
            temporary_upload_path,
            temporary_sanitized_path,
            expected_extension=original_extension,
            settings=settings,
        )

        final_path = user_directory / (
            f"{image_id.hex}{sanitized.extension}"
        )

        storage_key = (
            f"{user_id}/{image_id.hex}{sanitized.extension}"
        )

        try:
            os.replace(temporary_sanitized_path, final_path)
        except OSError as exc:
            raise ReferenceImageUploadError(
                "Unable to store the uploaded reference image."
            ) from exc



        return StoredReferenceImage(
            image_id=image_id,
            user_id=user_id,
            storage_key=storage_key,
            original_filename=original_filename,
            mime_type=sanitized.mime_type,
            file_size_bytes=sanitized.file_size_bytes,
            checksum_sha256=sanitized.checksum_sha256,
            width=sanitized.width,
            height=sanitized.height,
        )

    except ReferenceImageUploadError:
        raise

    except OSError as exc:
        raise ReferenceImageUploadError(
            "Unable to store the uploaded reference image."
        ) from exc

    finally:
        temporary_upload_path.unlink(missing_ok=True)
        temporary_sanitized_path.unlink(missing_ok=True)


def remove_stored_reference_image_file(
    storage_key: str,
    *,
    settings: Settings,
) -> None:
    """Remove a stored image using its validated relative storage key."""

    path = _resolve_storage_path(settings, storage_key)
    path.unlink(missing_ok=True)


async def register_reference_image_upload(
    upload: UploadFile,
    *,
    pool: asyncpg.Pool,
    user_id: UUID,
    settings: Settings,
) -> tuple[StoredReferenceImage, asyncpg.Record]:
    """Store an image and register its metadata in PostgreSQL."""

    stored_image = await store_reference_image_upload(
        upload,
        user_id=user_id,
        settings=settings,
    )

    try:
        database_record = await create_reference_image_record(
            pool,
            image_id=stored_image.image_id,
            user_id=stored_image.user_id,
            original_filename=stored_image.original_filename,
            storage_key=stored_image.storage_key,
            mime_type=stored_image.mime_type,
            file_size_bytes=stored_image.file_size_bytes,
            checksum_sha256=stored_image.checksum_sha256,
            width=stored_image.width,
            height=stored_image.height,
        )

    except BaseException:
        try:
            remove_stored_reference_image_file(
                stored_image.storage_key,
                settings=settings,
            )
        except Exception:
            logger.exception(
                "Failed to clean up reference image after database "
                "registration failed. Image ID: %s",
                stored_image.image_id,
            )

        raise

    return stored_image, database_record