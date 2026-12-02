"""Persistence for user-owned saved dashboards."""

import json
from typing import Any
from uuid import UUID

import asyncpg

CREATE_DASHBOARDS_TABLE = """
CREATE TABLE IF NOT EXISTS saved_dashboards (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_job_id UUID REFERENCES research_jobs(id) ON DELETE SET NULL,
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
    question TEXT NOT NULL,
    snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, source_job_id)
);

CREATE INDEX IF NOT EXISTS idx_saved_dashboards_user_updated
ON saved_dashboards (user_id, updated_at DESC);
"""


async def initialize_dashboards(pool: asyncpg.Pool) -> None:
    await pool.execute(CREATE_DASHBOARDS_TABLE)


def _decode_snapshot(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        value = json.loads(value)
    return value if isinstance(value, dict) else {}


def _summary(row: asyncpg.Record) -> dict[str, Any]:
    snapshot = _decode_snapshot(row["snapshot"])
    return {
        "id": row["id"],
        "title": row["title"],
        "question": row["question"],
        "source_job_id": row["source_job_id"],
        "chart_count": len(snapshot.get("charts", [])),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def create_saved_dashboard(
    pool: asyncpg.Pool,
    *,
    dashboard_id: UUID,
    user_id: UUID,
    source_job_id: UUID,
    title: str,
    question: str,
    snapshot: dict[str, Any],
) -> dict[str, Any]:
    row = await pool.fetchrow(
        """
        INSERT INTO saved_dashboards (
            id, user_id, source_job_id, title, question, snapshot
        )
        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
        ON CONFLICT (user_id, source_job_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            question = EXCLUDED.question,
            snapshot = EXCLUDED.snapshot,
            updated_at = NOW()
        RETURNING *
        """,
        dashboard_id,
        user_id,
        source_job_id,
        title,
        question,
        json.dumps(snapshot, ensure_ascii=False, default=str),
    )
    decoded = dict(row)
    decoded["snapshot"] = _decode_snapshot(decoded["snapshot"])
    decoded["chart_count"] = len(decoded["snapshot"].get("charts", []))
    return decoded


async def list_saved_dashboards(
    pool: asyncpg.Pool,
    user_id: UUID,
) -> list[dict[str, Any]]:
    rows = await pool.fetch(
        """
        SELECT * FROM saved_dashboards
        WHERE user_id = $1
        ORDER BY updated_at DESC
        """,
        user_id,
    )
    return [_summary(row) for row in rows]


async def get_saved_dashboard_for_user(
    pool: asyncpg.Pool,
    dashboard_id: UUID,
    user_id: UUID,
) -> dict[str, Any] | None:
    row = await pool.fetchrow(
        """
        SELECT * FROM saved_dashboards
        WHERE id = $1 AND user_id = $2
        """,
        dashboard_id,
        user_id,
    )
    if row is None:
        return None
    result = dict(row)
    result["snapshot"] = _decode_snapshot(result["snapshot"])
    result["chart_count"] = len(result["snapshot"].get("charts", []))
    return result


async def rename_saved_dashboard(
    pool: asyncpg.Pool,
    dashboard_id: UUID,
    user_id: UUID,
    title: str,
) -> dict[str, Any] | None:
    changed = await pool.fetchval(
        """
        UPDATE saved_dashboards
        SET title = $3, updated_at = NOW()
        WHERE id = $1 AND user_id = $2
        RETURNING TRUE
        """,
        dashboard_id,
        user_id,
        title,
    )
    if not changed:
        return None
    return await get_saved_dashboard_for_user(pool, dashboard_id, user_id)


async def delete_saved_dashboard(
    pool: asyncpg.Pool,
    dashboard_id: UUID,
    user_id: UUID,
) -> bool:
    deleted = await pool.fetchval(
        """
        DELETE FROM saved_dashboards
        WHERE id = $1 AND user_id = $2
        RETURNING TRUE
        """,
        dashboard_id,
        user_id,
    )
    return deleted is True
