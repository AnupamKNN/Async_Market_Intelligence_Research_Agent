from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class ResearchRequest(BaseModel):
    question: str = Field(max_length=5000)

    model_provider: Literal["ollama", "groq", "openai"] | None = None

    model_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Optional provider-specific model selection.",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value

    conversation_id: UUID | None = None

    dataset_id: UUID | None = Field(
        default=None,
        description="Optional user-owned uploaded dataset to analyse.",
    )

    reference_image_ids: list[UUID] = Field(
        default_factory=list,
        max_length=5,
        description="Optional user-owned visual reference images.",
    )

    @field_validator("reference_image_ids")
    @classmethod
    def validate_reference_image_ids(
        cls,
        value: list[UUID],
    ) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Duplicate reference image IDs are not allowed.")

        return value

    requested_sources: list[Literal["internal", "external"]] | None = Field(
        default=None,
        min_length=1,
    )

    start_date: date | None = None
    end_date: date | None = None
    fred_series_ids: list[str] = Field(default_factory=list)
    news_query: str | None = None
    max_articles: int = Field(default=5, ge=1, le=30)
    product_limit: int | None = Field(
        default=None,
        ge=1,
    )

    @field_validator("model_id")
    @classmethod
    def validate_model_id(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError("Model ID cannot be empty.")

        return value

    @model_validator(mode="after")
    def validate_model_selection(self):
        if (self.model_provider is None) != (self.model_id is None):
            raise ValueError(
                "Model provider and model ID must be supplied together."
            )

        return self


class ResearchJobRevisionRequest(BaseModel):
    question: str = Field(max_length=5000)
    product_limit: int | None = Field(
        default=None,
        ge=1,
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


class ResearchJobAccepted(BaseModel):
    job_id: UUID
    conversation_id: UUID
    status: Literal["queued"]
    status_url: str
    events_url: str


class ResearchJobResponse(BaseModel):
    job_id: UUID
    question: str
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "cancelled",
    ]
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


class ResearchJobCancellationResponse(BaseModel):
    job_id: UUID
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "cancelled",
    ]
    cancellation_requested: bool
