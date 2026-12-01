"""Persistence for encrypted, per-user provider credentials."""

from __future__ import annotations

from uuid import UUID

import asyncpg


async def upsert_provider_credential(
    pool: asyncpg.Pool,
    user_id: UUID,
    provider: str,
    encrypted_api_key: str,
    key_hint: str,
) -> None:
    await pool.execute(
        """
        INSERT INTO user_provider_credentials (
            user_id, provider, encrypted_api_key, key_hint
        ) VALUES ($1, $2, $3, $4)
        ON CONFLICT (user_id, provider) DO UPDATE
        SET encrypted_api_key = EXCLUDED.encrypted_api_key,
            key_hint = EXCLUDED.key_hint,
            updated_at = NOW()
        """,
        user_id, provider, encrypted_api_key, key_hint,
    )


async def get_provider_credentials(
    pool: asyncpg.Pool,
    user_id: UUID,
) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT provider, encrypted_api_key, key_hint
        FROM user_provider_credentials
        WHERE user_id = $1
        """,
        user_id,
    )


async def get_provider_credential(
    pool: asyncpg.Pool,
    user_id: UUID,
    provider: str,
) -> asyncpg.Record | None:
    return await pool.fetchrow(
        """
        SELECT provider, encrypted_api_key, key_hint
        FROM user_provider_credentials
        WHERE user_id = $1 AND provider = $2
        """,
        user_id, provider,
    )


async def delete_provider_credential(
    pool: asyncpg.Pool,
    user_id: UUID,
    provider: str,
) -> None:
    await pool.execute(
        "DELETE FROM user_provider_credentials WHERE user_id = $1 AND provider = $2",
        user_id, provider,
    )
