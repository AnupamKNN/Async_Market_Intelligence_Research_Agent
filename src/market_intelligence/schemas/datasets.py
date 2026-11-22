from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class DatasetColumnResponse(BaseModel):
    ordinal_position: int = Field(ge=0)
    column_name: str
    normalized_name: str
    inferred_type: Literal[
        "integer",
        "number",
        "boolean",
        "date",
        "datetime",
        "string",
        "unknown",
    ]
    null_count: int = Field(ge=0)
    distinct_count: int | None = Field(default=None, ge=0)


class DatasetUploadResponse(BaseModel):
    dataset_id: UUID
    name: str
    original_filename: str
    file_format: Literal["csv", "xlsx"]
    mime_type: str
    file_size_bytes: int = Field(gt=0)
    checksum_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    status: Literal["ready"]
    row_count: int = Field(gt=0)
    column_count: int = Field(gt=0)

    created_at: datetime

    columns: list[DatasetColumnResponse]
