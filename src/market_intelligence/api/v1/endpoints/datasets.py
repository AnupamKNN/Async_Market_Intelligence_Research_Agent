"""Dataset upload API endpoints."""

import logging
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from market_intelligence.api.v1.dependencies import (
    get_authenticated_session,
    validate_csrf,
)
from market_intelligence.schemas.datasets import (
    DatasetColumnResponse,
    DatasetUploadResponse,
)
from market_intelligence.services.dataset_ingestion import (
    DatasetTooLargeError,
    DatasetUploadError,
    ingest_dataset_upload,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])

logger = logging.getLogger(__name__)


@router.post(
    "",
    response_model=DatasetUploadResponse,
    status_code=201,
)
async def upload_dataset(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    session: Annotated[
        asyncpg.Record,
        Depends(get_authenticated_session),
    ],
    name: Annotated[str | None, Form(max_length=120)] = None,
) -> DatasetUploadResponse:
    """Upload, validate and register a dataset for the authenticated user."""

    try:
        validate_csrf(request, session)

        result = await ingest_dataset_upload(
            file,
            pool=request.app.state.db_pool,
            user_id=session["user_id"],
            settings=request.app.state.settings,
            name=name,
        )

    except DatasetTooLargeError as exc:
        raise HTTPException(
            status_code=413,
            detail=str(exc),
        ) from exc

    except DatasetUploadError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Dataset upload failed for user %s.",
            session["user_id"],
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process the dataset upload.",
        ) from exc

    finally:
        await file.close()

    stored_file = result.stored_file
    record = result.database_record

    columns = [
        DatasetColumnResponse(
            ordinal_position=column.ordinal_position,
            column_name=column.column_name,
            normalized_name=column.normalized_name,
            inferred_type=column.inferred_type,
            null_count=column.null_count,
            distinct_count=column.distinct_count,
        )
        for column in stored_file.profile.columns
    ]

    return DatasetUploadResponse(
        dataset_id=record["id"],
        name=record["name"],
        original_filename=record["original_filename"],
        file_format=record["file_format"],
        mime_type=record["mime_type"],
        file_size_bytes=record["file_size_bytes"],
        checksum_sha256=record["checksum_sha256"].strip(),
        status=record["status"],
        row_count=record["row_count"],
        column_count=record["column_count"],
        created_at=record["created_at"],
        columns=columns,
    )
