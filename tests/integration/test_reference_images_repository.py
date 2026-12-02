from uuid import uuid4

import pytest

from market_intelligence.core.config import Settings
from market_intelligence.db.pool import create_database_pool
from market_intelligence.db.repositories.auth import (
    create_email_user,
    initialize_auth_tables,
)
from market_intelligence.db.repositories.reference_images import (
    create_reference_image_record,
    get_reference_image_for_user,
    get_reference_images_for_user,
    initialize_reference_image_tables,
)
from market_intelligence.db.repositories.research_jobs import (
    initialize_research_jobs,
)


@pytest.fixture
async def db_pool():
    pool = await create_database_pool(Settings())

    try:
        await initialize_research_jobs(pool)
        await initialize_auth_tables(pool)
        await initialize_reference_image_tables(pool)

        yield pool

    finally:
        await pool.close()


@pytest.fixture
async def image_user(db_pool):
    user_id = uuid4()

    await create_email_user(
        db_pool,
        user_id,
        f"reference-image-{user_id}@example.test",
        "Reference Image Test User",
        "test-password-hash",
    )

    yield user_id

    await db_pool.execute(
        "DELETE FROM users WHERE id = $1",
        user_id,
    )


async def create_test_image_record(
    db_pool,
    *,
    user_id,
    image_id=None,
    filename="dashboard.png",
):
    image_id = image_id or uuid4()

    return await create_reference_image_record(
        db_pool,
        image_id=image_id,
        user_id=user_id,
        original_filename=filename,
        storage_key=f"{user_id}/{image_id.hex}.png",
        mime_type="image/png",
        file_size_bytes=1024,
        checksum_sha256="a" * 64,
        width=1920,
        height=1080,
    )


@pytest.mark.asyncio
async def test_create_reference_image_record(
    db_pool,
    image_user,
):
    image_id = uuid4()

    result = await create_test_image_record(
        db_pool,
        user_id=image_user,
        image_id=image_id,
    )

    assert result["id"] == image_id
    assert result["user_id"] == image_user
    assert result["original_filename"] == "dashboard.png"
    assert result["mime_type"] == "image/png"
    assert result["file_size_bytes"] == 1024
    assert result["checksum_sha256"].strip() == "a" * 64
    assert result["width"] == 1920
    assert result["height"] == 1080


@pytest.mark.asyncio
async def test_get_reference_image_for_user_enforces_ownership(
    db_pool,
    image_user,
):
    image_id = uuid4()
    another_user_id = uuid4()

    await create_test_image_record(
        db_pool,
        user_id=image_user,
        image_id=image_id,
    )

    owned_image = await get_reference_image_for_user(
        db_pool,
        image_id,
        image_user,
    )

    unauthorized_image = await get_reference_image_for_user(
        db_pool,
        image_id,
        another_user_id,
    )

    assert owned_image is not None
    assert owned_image["id"] == image_id
    assert unauthorized_image is None


@pytest.mark.asyncio
async def test_get_reference_images_preserves_requested_order(
    db_pool,
    image_user,
):
    first_id = uuid4()
    second_id = uuid4()

    await create_test_image_record(
        db_pool,
        user_id=image_user,
        image_id=first_id,
        filename="first.png",
    )

    await create_test_image_record(
        db_pool,
        user_id=image_user,
        image_id=second_id,
        filename="second.png",
    )

    results = await get_reference_images_for_user(
        db_pool,
        [second_id, first_id],
        image_user,
    )

    assert [record["id"] for record in results] == [
        second_id,
        first_id,
    ]


@pytest.mark.asyncio
async def test_get_reference_images_excludes_other_users(
    db_pool,
    image_user,
):
    image_id = uuid4()
    another_user_id = uuid4()

    await create_test_image_record(
        db_pool,
        user_id=image_user,
        image_id=image_id,
    )

    results = await get_reference_images_for_user(
        db_pool,
        [image_id],
        another_user_id,
    )

    assert results == []


@pytest.mark.asyncio
async def test_get_reference_images_empty_list(
    db_pool,
    image_user,
):
    results = await get_reference_images_for_user(
        db_pool,
        [],
        image_user,
    )

    assert results == []