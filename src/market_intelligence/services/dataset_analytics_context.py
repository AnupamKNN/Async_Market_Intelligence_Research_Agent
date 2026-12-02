"""Private execution context for uploaded-dataset analytics."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class UploadedDatasetContext:
    """Verified dataset resources available to the research graph."""

    dataset_id: UUID
    dataset_name: str
    file_path: Path
    file_format: Literal["csv", "xlsx"]
    row_count: int
    column_count: int
    columns: tuple[Mapping[str, Any], ...]
    original_filename: str | None = None
