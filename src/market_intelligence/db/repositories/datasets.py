import json
from uuid import UUID, uuid4

import asyncpg

from market_intelligence.ingestion.dataset_parser import DatasetProfile

"""Database operations for user-managed datasets."""

CREATE_DATASET_TABLES = """
CREATE TABLE IF NOT EXISTS datasets (
    id UUID PRIMARY KEY,

    user_id UUID NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    name TEXT NOT NULL,
    original_filename TEXT NOT NULL,

    storage_key TEXT NOT NULL UNIQUE,

    file_format TEXT NOT NULL
        CHECK (file_format IN ('csv', 'xlsx')),

    mime_type TEXT NOT NULL,

    file_size_bytes BIGINT NOT NULL
        CHECK (file_size_bytes > 0),

    checksum_sha256 CHAR(64) NOT NULL,

    status TEXT NOT NULL DEFAULT 'uploaded'
        CHECK (
            status IN (
                'uploaded',
                'validating',
                'ingesting',
                'ready',
                'failed'
            )
        ),

    row_count BIGINT
        CHECK (row_count IS NULL OR row_count >= 0),

    column_count INTEGER
        CHECK (column_count IS NULL OR column_count >= 0),

    schema_metadata JSONB NOT NULL DEFAULT '{}'::JSONB,

    error_message TEXT,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_datasets_user_created
    ON datasets (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_datasets_user_status
    ON datasets (user_id, status);


CREATE TABLE IF NOT EXISTS dataset_columns (
    id UUID PRIMARY KEY,

    dataset_id UUID NOT NULL
        REFERENCES datasets(id) ON DELETE CASCADE,

    ordinal_position INTEGER NOT NULL
        CHECK (ordinal_position >= 0),

    column_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    inferred_type TEXT NOT NULL,

    null_count BIGINT
        CHECK (null_count IS NULL OR null_count >= 0),

    distinct_count BIGINT
        CHECK (distinct_count IS NULL OR distinct_count >= 0),

    column_metadata JSONB NOT NULL DEFAULT '{}'::JSONB,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (dataset_id, normalized_name),
    UNIQUE (dataset_id, ordinal_position)
);

CREATE INDEX IF NOT EXISTS idx_dataset_columns_dataset
    ON dataset_columns (dataset_id, ordinal_position);
"""


async def initialize_dataset_tables(
    pool: asyncpg.Pool,
) -> None:
    """Initialize dataset registry and column metadata tables."""

    await pool.execute(CREATE_DATASET_TABLES)


async def create_dataset_record(
    pool: asyncpg.Pool,
    *,
    dataset_id: UUID,
    user_id: UUID,
    name: str,
    original_filename: str,
    storage_key: str,
    file_format: str,
    mime_type: str,
    file_size_bytes: int,
    checksum_sha256: str,
    profile: DatasetProfile,
) -> asyncpg.Record:
    """Create a dataset and its inferred column metadata atomically."""

    schema_metadata = json.dumps(
        {
            "profile_version": 1,
            "format": file_format,
        }
    )

    async with pool.acquire() as connection:
        async with connection.transaction():
            dataset = await connection.fetchrow(
                """
                INSERT INTO datasets (
                    id,
                    user_id,
                    name,
                    original_filename,
                    storage_key,
                    file_format,
                    mime_type,
                    file_size_bytes,
                    checksum_sha256,
                    status,
                    row_count,
                    column_count,
                    schema_metadata
                )
                VALUES (
                    $1, $2, $3, $4, $5, $6, $7,
                    $8, $9, 'ready', $10, $11, $12::JSONB
                )
                RETURNING *
                """,
                dataset_id,
                user_id,
                name,
                original_filename,
                storage_key,
                file_format,
                mime_type,
                file_size_bytes,
                checksum_sha256,
                profile.row_count,
                profile.column_count,
                schema_metadata,
            )

            column_records = [
                (
                    uuid4(),
                    dataset_id,
                    column.ordinal_position,
                    column.column_name,
                    column.normalized_name,
                    column.inferred_type,
                    column.null_count,
                    column.distinct_count,
                    json.dumps({"distinct_count_is_exact": (column.distinct_count is not None)}),
                )
                for column in profile.columns
            ]

            await connection.executemany(
                """
                INSERT INTO dataset_columns (
                    id,
                    dataset_id,
                    ordinal_position,
                    column_name,
                    normalized_name,
                    inferred_type,
                    null_count,
                    distinct_count,
                    column_metadata
                )
                VALUES (
                    $1, $2, $3, $4, $5, $6, $7, $8, $9::JSONB
                )
                """,
                column_records,
            )

    return dataset
