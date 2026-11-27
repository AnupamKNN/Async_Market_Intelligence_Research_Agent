"""Database repository for user-uploaded reference images."""

from uuid import UUID

import asyncpg

CREATE_REFERENCE_IMAGE_TABLES = """
CREATE TABLE IF NOT EXISTS reference_images (
    id UUID PRIMARY KEY,

    user_id UUID NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    original_filename TEXT NOT NULL
        CHECK (length(original_filename) BETWEEN 1 AND 255),

    storage_key TEXT NOT NULL UNIQUE,

    mime_type TEXT NOT NULL
        CHECK (
            mime_type IN (
                'image/png',
                'image/jpeg',
                'image/webp'
            )
        ),

    file_size_bytes BIGINT NOT NULL
        CHECK (file_size_bytes > 0),

    checksum_sha256 CHAR(64) NOT NULL
        CHECK (
            checksum_sha256 ~ '^[0-9a-f]{64}$'
        ),

    width INTEGER NOT NULL
        CHECK (width > 0),

    height INTEGER NOT NULL
        CHECK (height > 0),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reference_images_user_created
    ON reference_images (user_id, created_at DESC);
"""


async def initialize_reference_image_tables(
    pool: asyncpg.Pool,
) -> None:
    """Initialize reference-image metadata tables."""

    await pool.execute(CREATE_REFERENCE_IMAGE_TABLES)


async def create_reference_image_record(
    pool: asyncpg.Pool,
    *,
    image_id: UUID,
    user_id: UUID,
    original_filename: str,
    storage_key: str,
    mime_type: str,
    file_size_bytes: int,
    checksum_sha256: str,
    width: int,
    height: int,
) -> asyncpg.Record:
    """Register metadata for a successfully stored reference image."""

    return await pool.fetchrow(
        """
        INSERT INTO reference_images (
            id,
            user_id,
            original_filename,
            storage_key,
            mime_type,
            file_size_bytes,
            checksum_sha256,
            width,
            height
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
        RETURNING *
        """,
        image_id,
        user_id,
        original_filename,
        storage_key,
        mime_type,
        file_size_bytes,
        checksum_sha256,
        width,
        height,
    )


async def get_reference_image_for_user(
    pool: asyncpg.Pool,
    image_id: UUID,
    user_id: UUID,
) -> asyncpg.Record | None:
    """Retrieve a reference image only when it belongs to the user."""

    return await pool.fetchrow(
        """
        SELECT *
        FROM reference_images
        WHERE id = $1
          AND user_id = $2
        """,
        image_id,
        user_id,
    )


async def get_reference_images_for_user(
    pool: asyncpg.Pool,
    image_ids: list[UUID],
    user_id: UUID,
) -> list[asyncpg.Record]:
    """Retrieve multiple owned images while preserving requested order."""

    if not image_ids:
        return []

    return await pool.fetch(
        """
        WITH requested_images AS (
            SELECT id, ordinal
            FROM unnest($1::uuid[])
                WITH ORDINALITY AS requested(id, ordinal)
        )
        SELECT reference_images.*
        FROM requested_images
        JOIN reference_images
            ON reference_images.id = requested_images.id
        WHERE reference_images.user_id = $2
        ORDER BY requested_images.ordinal
        """,
        image_ids,
        user_id,
    )