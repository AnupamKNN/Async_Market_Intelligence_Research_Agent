"""Schemas for saved research dashboards."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class DashboardCreateRequest(BaseModel):
    job_id: UUID
    title: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        title = " ".join(value.split())
        if not title:
            raise ValueError("Dashboard title cannot be empty.")
        return title


class DashboardRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        title = " ".join(value.split())
        if not title:
            raise ValueError("Dashboard title cannot be empty.")
        return title


class DashboardSummary(BaseModel):
    id: UUID
    title: str
    question: str
    source_job_id: UUID | None
    chart_count: int
    created_at: datetime
    updated_at: datetime


class DashboardDetail(DashboardSummary):
    snapshot: dict[str, Any]
