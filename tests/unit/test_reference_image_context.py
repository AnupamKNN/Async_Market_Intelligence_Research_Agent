from uuid import uuid4

import pytest

from market_intelligence.core.config import Settings
from market_intelligence.services import reference_image_context as image_context
from market_intelligence.services.reference_image_storage import (
    ReferenceImageIntegrityError,
)


def _settings():
    return Settings.model_construct(
        reference_image_max_per_request=5,
    )


async def test_returns_verified_images_in_requested_order(
    tmp_path,
    monkeypatch,
):
    user_id = uuid4()
    image_ids = [uuid4(), uuid4()]

    records = [
        {"id": image_ids[0], "mime_type": "image/png"},
        {"id": image_ids[1], "mime_type": "image/jpeg"},
    ]

    async def fake_get_images(pool, requested_ids, owner_id):
        assert requested_ids == image_ids
        assert owner_id == user_id
        return records

    async def fake_resolve(record, *, expected_user_id, settings):
        assert expected_user_id == user_id
        return tmp_path / f"{record['id']}.image"

    monkeypatch.setattr(
        image_context,
        "get_reference_images_for_user",
        fake_get_images,
    )
    monkeypatch.setattr(
        image_context,
        "resolve_registered_reference_image_file",
        fake_resolve,
    )

    result = await image_context.load_verified_reference_images(
        object(),
        [str(image_id) for image_id in image_ids],
        user_id,
        _settings(),
    )

    assert result == [
        (tmp_path / f"{image_ids[0]}.image", "image/png"),
        (tmp_path / f"{image_ids[1]}.image", "image/jpeg"),
    ]


async def test_returns_empty_list_without_querying_database(monkeypatch):
    async def unexpected_query(*args, **kwargs):
        raise AssertionError("Database should not be queried.")

    monkeypatch.setattr(
        image_context,
        "get_reference_images_for_user",
        unexpected_query,
    )

    result = await image_context.load_verified_reference_images(
        object(),
        [],
        None,
        _settings(),
    )

    assert result == []


async def test_rejects_missing_owner():
    with pytest.raises(ValueError, match="without an owner"):
        await image_context.load_verified_reference_images(
            object(),
            [str(uuid4())],
            None,
            _settings(),
        )


async def test_rejects_invalid_image_id():
    with pytest.raises(ValueError, match="invalid reference-image ID"):
        await image_context.load_verified_reference_images(
            object(),
            ["not-a-uuid"],
            uuid4(),
            _settings(),
        )


async def test_rejects_duplicate_image_ids():
    image_id = uuid4()

    with pytest.raises(ValueError, match="duplicate"):
        await image_context.load_verified_reference_images(
            object(),
            [str(image_id), str(image_id)],
            uuid4(),
            _settings(),
        )


async def test_rejects_image_count_above_configured_limit():
    image_ids = [uuid4() for _ in range(6)]

    with pytest.raises(ValueError, match="exceeds"):
        await image_context.load_verified_reference_images(
            object(),
            [str(image_id) for image_id in image_ids],
            uuid4(),
            _settings(),
        )


async def test_rejects_images_not_owned_by_user(monkeypatch):
    async def fake_get_images(*args, **kwargs):
        return []

    monkeypatch.setattr(
        image_context,
        "get_reference_images_for_user",
        fake_get_images,
    )

    with pytest.raises(ValueError, match="missing reference image"):
        await image_context.load_verified_reference_images(
            object(),
            [str(uuid4())],
            uuid4(),
            _settings(),
        )


async def test_propagates_storage_integrity_failure(monkeypatch):
    image_id = uuid4()
    user_id = uuid4()

    async def fake_get_images(*args, **kwargs):
        return [{"id": image_id, "mime_type": "image/png"}]

    async def fake_resolve(*args, **kwargs):
        raise ReferenceImageIntegrityError(
            "The stored reference-image checksum does not match its metadata."
        )

    monkeypatch.setattr(
        image_context,
        "get_reference_images_for_user",
        fake_get_images,
    )
    monkeypatch.setattr(
        image_context,
        "resolve_registered_reference_image_file",
        fake_resolve,
    )

    with pytest.raises(
        ReferenceImageIntegrityError,
        match="checksum",
    ):
        await image_context.load_verified_reference_images(
            object(),
            [str(image_id)],
            user_id,
            _settings(),
        )
