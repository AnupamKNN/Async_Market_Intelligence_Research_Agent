import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from market_intelligence.db.repositories.dashboards import create_saved_dashboard
from market_intelligence.schemas.dashboards import DashboardDetail


class FakePool:
    def __init__(self, row):
        self.row = row

    async def fetchrow(self, query, *args):
        return self.row


@pytest.mark.asyncio
async def test_create_saved_dashboard_returns_chart_count_for_detail_response():
    dashboard_id = uuid4()
    user_id = uuid4()
    job_id = uuid4()
    now = datetime.now(UTC)
    snapshot = {
        "title": "Sales Performance Dashboard",
        "charts": [{"id": "revenue"}, {"id": "orders"}],
    }
    pool = FakePool(
        {
            "id": dashboard_id,
            "user_id": user_id,
            "source_job_id": job_id,
            "title": snapshot["title"],
            "question": "Generate a sales dashboard",
            "snapshot": json.dumps(snapshot),
            "created_at": now,
            "updated_at": now,
        }
    )

    saved = await create_saved_dashboard(
        pool,
        dashboard_id=dashboard_id,
        user_id=user_id,
        source_job_id=job_id,
        title=snapshot["title"],
        question="Generate a sales dashboard",
        snapshot=snapshot,
    )

    detail = DashboardDetail(**saved)
    assert detail.id == dashboard_id
    assert detail.chart_count == 2
    assert detail.snapshot["title"] == snapshot["title"]
