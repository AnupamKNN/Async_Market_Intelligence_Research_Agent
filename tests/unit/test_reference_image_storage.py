import hashlib
import os
import stat
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import UploadFile
from PIL import Image

from market_intelligence.core.config import Settings
from market_intelligence.services import reference_image_storage
from market_intelligence.services.reference_image_storage import (
    ReferenceImageIntegrityError,
    ReferenceImageTooLargeError,
    ReferenceImageUploadError,
    register_reference_image_upload,
    remove_stored_reference_image_file,
    resolve_registered_reference_image_file,
    store_reference_image_upload,
)


def create_upload(filename: str, content: bytes) -> UploadFile:
    return UploadFile(
        filename=filename,
        file=BytesIO(content),
    )


def create_image_bytes(
    image_format: str = "PNG",
    size: tuple[int, int] = (100, 80),
) -> bytes:
    """Generate a valid image in memory."""

    image = Image.new("RGB", size, color=(40, 120, 200))
    buffer = BytesIO()
    image.save(buffer, format=image_format)

    return buffer.getvalue()


def create_settings(
    storage_dir: Path,
    *,
    max_upload_bytes: int = 10 * 1024 * 1024,
    max_pixels: int = 40_000_000,
) -> Settings:
    return Settings(
        reference_image_storage_dir=storage_dir,
        reference_image_max_upload_bytes=max_upload_bytes,
        reference_image_max_pixels=max_pixels,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("image_format", "filename", "expected_mime", "expected_extension"),
    [
        ("PNG", "dashboard.png", "image/png", ".png"),
        ("JPEG", "dashboard.jpg", "image/jpeg", ".jpg"),
        ("WEBP", "dashboard.webp", "image/webp", ".webp"),
    ],
)
async def test_store_valid_reference_image(
    tmp_path: Path,
    image_format: str,
    filename: str,
    expected_mime: str,
    expected_extension: str,
) -> None:
    user_id = uuid4()
    content = create_image_bytes(image_format)

    result = await store_reference_image_upload(
        create_upload(filename, content),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    stored_path = tmp_path / result.storage_key

    assert result.user_id == user_id
    assert result.original_filename == filename
    assert result.mime_type == expected_mime
    assert result.storage_key.endswith(expected_extension)
    assert result.file_size_bytes == stored_path.stat().st_size
    assert result.checksum_sha256 == hashlib.sha256(
        stored_path.read_bytes()
    ).hexdigest()

    assert result.width == 100
    assert result.height == 80
    assert stored_path.is_file()

    with Image.open(stored_path) as stored_image:
        assert stored_image.format == image_format
        assert stored_image.size == (100, 80)
        assert getattr(stored_image, "n_frames", 1) == 1


@pytest.mark.asyncio
async def test_reject_unsupported_extension(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ReferenceImageUploadError,
        match="Unsupported image extension",
    ):
        await store_reference_image_upload(
            create_upload("dashboard.gif", b"not an image"),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*"))


@pytest.mark.asyncio
async def test_reject_invalid_image_content(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ReferenceImageUploadError,
        match="not a valid image",
    ):
        await store_reference_image_upload(
            create_upload("dashboard.png", b"this is not a PNG"),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.png"))


@pytest.mark.asyncio
async def test_reject_extension_format_mismatch(
    tmp_path: Path,
) -> None:
    content = create_image_bytes("PNG")

    with pytest.raises(
        ReferenceImageUploadError,
        match="extension does not match",
    ):
        await store_reference_image_upload(
            create_upload("dashboard.jpg", content),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.png"))


@pytest.mark.asyncio
async def test_reject_oversized_upload(
    tmp_path: Path,
) -> None:
    settings = create_settings(
        tmp_path,
        max_upload_bytes=20,
    )

    with pytest.raises(ReferenceImageTooLargeError):
        await store_reference_image_upload(
            create_upload("dashboard.png", b"x" * 21),
            user_id=uuid4(),
            settings=settings,
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.png"))


@pytest.mark.asyncio
async def test_reject_excessive_pixel_count(
    tmp_path: Path,
) -> None:
    content = create_image_bytes(
        "PNG",
        size=(101, 101),
    )

    settings = create_settings(
        tmp_path,
        max_pixels=10_000,
    )

    with pytest.raises(
        ReferenceImageUploadError,
        match="pixel count",
    ):
        await store_reference_image_upload(
            create_upload("large.png", content),
            user_id=uuid4(),
            settings=settings,
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.png"))


@pytest.mark.asyncio
async def test_reject_animated_webp(
    tmp_path: Path,
) -> None:
    first_frame = Image.new("RGB", (50, 50), color="red")
    second_frame = Image.new("RGB", (50, 50), color="blue")

    buffer = BytesIO()

    first_frame.save(
        buffer,
        format="WEBP",
        save_all=True,
        append_images=[second_frame],
        duration=100,
        loop=0,
    )

    with pytest.raises(
        ReferenceImageUploadError,
        match="Animated images are not supported",
    ):
        await store_reference_image_upload(
            create_upload("animated.webp", buffer.getvalue()),
            user_id=uuid4(),
            settings=create_settings(tmp_path),
        )

    assert not list(tmp_path.rglob("*.part"))
    assert not list(tmp_path.rglob("*.webp"))


@pytest.mark.asyncio
async def test_filename_path_components_are_removed(
    tmp_path: Path,
) -> None:
    result = await store_reference_image_upload(
        create_upload(
            "../private/dashboard.png",
            create_image_bytes("PNG"),
        ),
        user_id=uuid4(),
        settings=create_settings(tmp_path),
    )

    assert result.original_filename == "dashboard.png"
    assert (tmp_path / result.storage_key).is_file()


@pytest.mark.asyncio
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions only")
async def test_uploaded_image_uses_restricted_permissions(
    tmp_path: Path,
) -> None:
    user_id = uuid4()

    result = await store_reference_image_upload(
        create_upload(
            "dashboard.png",
            create_image_bytes("PNG"),
        ),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    user_directory = tmp_path / str(user_id)
    stored_file = tmp_path / result.storage_key

    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700
    assert stat.S_IMODE(user_directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(stored_file.stat().st_mode) == 0o600


@pytest.mark.asyncio
async def test_resolve_registered_image_verifies_integrity(
    tmp_path: Path,
) -> None:
    user_id = uuid4()

    result = await store_reference_image_upload(
        create_upload(
            "dashboard.png",
            create_image_bytes("PNG"),
        ),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    image_record = {
        "user_id": user_id,
        "storage_key": result.storage_key,
        "mime_type": result.mime_type,
        "file_size_bytes": result.file_size_bytes,
        "checksum_sha256": result.checksum_sha256,
        "width": result.width,
        "height": result.height,
    }

    verified_path = await resolve_registered_reference_image_file(
        image_record,
        expected_user_id=user_id,
        settings=create_settings(tmp_path),
    )

    assert verified_path.is_file()
    assert verified_path == tmp_path / result.storage_key

    # Change one byte without changing the file size.
    content = bytearray(verified_path.read_bytes())
    content[0] ^= 1
    verified_path.write_bytes(content)

    with pytest.raises(
        ReferenceImageIntegrityError,
        match="checksum",
    ):
        await resolve_registered_reference_image_file(
            image_record,
            expected_user_id=user_id,
            settings=create_settings(tmp_path),
        )


@pytest.mark.asyncio
async def test_resolve_rejects_another_users_image(
    tmp_path: Path,
) -> None:
    user_id = uuid4()
    another_user_id = uuid4()

    result = await store_reference_image_upload(
        create_upload(
            "dashboard.png",
            create_image_bytes("PNG"),
        ),
        user_id=user_id,
        settings=create_settings(tmp_path),
    )

    image_record = {
        "user_id": user_id,
        "storage_key": result.storage_key,
        "mime_type": result.mime_type,
        "file_size_bytes": result.file_size_bytes,
        "checksum_sha256": result.checksum_sha256,
        "width": result.width,
        "height": result.height,
    }

    with pytest.raises(
        ReferenceImageIntegrityError,
        match="ownership",
    ):
        await resolve_registered_reference_image_file(
            image_record,
            expected_user_id=another_user_id,
            settings=create_settings(tmp_path),
        )


def test_remove_stored_reference_image_file(
    tmp_path: Path,
) -> None:
    settings = create_settings(tmp_path)
    user_id = uuid4()

    user_directory = tmp_path / str(user_id)
    user_directory.mkdir(parents=True)

    image_path = user_directory / "dashboard.png"
    image_path.write_bytes(create_image_bytes("PNG"))

    remove_stored_reference_image_file(
        f"{user_id}/dashboard.png",
        settings=settings,
    )

    assert not image_path.exists()


def test_remove_rejects_path_traversal(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ValueError,
        match="Invalid reference-image storage key",
    ):
        remove_stored_reference_image_file(
            "../outside.png",
            settings=create_settings(tmp_path),
        )


@pytest.mark.asyncio
async def test_registration_failure_removes_stored_image(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    settings = create_settings(tmp_path)

    async def fail_database_registration(*args, **kwargs):
        raise RuntimeError("Simulated database failure.")

    monkeypatch.setattr(
        reference_image_storage,
        "create_reference_image_record",
        fail_database_registration,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated database failure",
    ):
        await register_reference_image_upload(
            create_upload(
                "dashboard.png",
                create_image_bytes("PNG"),
            ),
            pool=object(),
            user_id=user_id,
            settings=settings,
        )

    assert not list(tmp_path.rglob("*.png"))
    assert not list(tmp_path.rglob("*.part"))