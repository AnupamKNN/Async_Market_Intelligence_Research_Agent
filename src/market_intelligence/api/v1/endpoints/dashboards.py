"""Saved dashboard endpoints."""

from typing import Annotated
from uuid import UUID, uuid4

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from market_intelligence.api.v1.dependencies import (
    get_authenticated_session,
    validate_csrf,
)
from market_intelligence.db.repositories.dashboards import (
    create_saved_dashboard,
    delete_saved_dashboard,
    get_saved_dashboard_for_user,
    list_saved_dashboards,
    rename_saved_dashboard,
)
from market_intelligence.db.repositories.research_jobs import get_research_job_for_user
from market_intelligence.schemas.dashboards import (
    DashboardCreateRequest,
    DashboardDetail,
    DashboardRenameRequest,
    DashboardSummary,
)
from market_intelligence.services.dashboard_builder import build_dashboard_snapshot

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])


@router.get("", response_model=list[DashboardSummary])
async def list_dashboards(
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> list[DashboardSummary]:
    rows = await list_saved_dashboards(request.app.state.db_pool, session["user_id"])
    return [DashboardSummary(**row) for row in rows]


@router.post("", response_model=DashboardDetail, status_code=status.HTTP_201_CREATED)
async def save_dashboard(
    payload: DashboardCreateRequest,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> DashboardDetail:
    validate_csrf(request, session)
    pool = request.app.state.db_pool
    job = await get_research_job_for_user(pool, payload.job_id, session["user_id"])

    if job is None:
        raise HTTPException(status_code=404, detail="Research job not found.")
    if job["status"] != "completed" or not isinstance(job["result"], dict):
        raise HTTPException(status_code=409, detail="Only completed research jobs can be saved as dashboards.")

    existing_snapshot = job["result"].get("dashboard")
    if isinstance(existing_snapshot, dict):
        snapshot = dict(existing_snapshot)
    else:
        try:
            snapshot = build_dashboard_snapshot(job["question"], job["result"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    title = payload.title or snapshot["title"]
    snapshot["title"] = title
    saved = await create_saved_dashboard(
        pool,
        dashboard_id=uuid4(),
        user_id=session["user_id"],
        source_job_id=payload.job_id,
        title=title,
        question=job["question"],
        snapshot=snapshot,
    )
    return DashboardDetail(**saved)


@router.get("/{dashboard_id}", response_model=DashboardDetail)
async def get_dashboard(
    dashboard_id: UUID,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> DashboardDetail:
    dashboard = await get_saved_dashboard_for_user(
        request.app.state.db_pool,
        dashboard_id,
        session["user_id"],
    )
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard not found.")
    return DashboardDetail(**dashboard)


@router.patch("/{dashboard_id}", response_model=DashboardDetail)
async def update_dashboard(
    dashboard_id: UUID,
    payload: DashboardRenameRequest,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> DashboardDetail:
    validate_csrf(request, session)
    dashboard = await rename_saved_dashboard(
        request.app.state.db_pool,
        dashboard_id,
        session["user_id"],
        payload.title,
    )
    if dashboard is None:
        raise HTTPException(status_code=404, detail="Dashboard not found.")
    return DashboardDetail(**dashboard)


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_dashboard(
    dashboard_id: UUID,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> Response:
    validate_csrf(request, session)
    deleted = await delete_saved_dashboard(
        request.app.state.db_pool,
        dashboard_id,
        session["user_id"],
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Dashboard not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
