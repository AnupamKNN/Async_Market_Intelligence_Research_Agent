from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ReferenceImageUploadResponse(BaseModel):
    image_id: UUID
    original_filename: str

    mime_type: Literal[
        "image/png",
        "image/jpeg",
        "image/webp",
    ]

    file_size_bytes: int = Field(gt=0)
    checksum_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    width: int = Field(gt=0)
    height: int = Field(gt=0)

    created_at: datetime