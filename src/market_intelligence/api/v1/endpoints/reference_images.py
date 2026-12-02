"""Reference-image upload API endpoints."""

import logging
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from market_intelligence.api.v1.dependencies import (
    get_authenticated_session,
    validate_csrf,
)
from market_intelligence.schemas.reference_images import (
    ReferenceImageUploadResponse,
)
from market_intelligence.services.reference_image_storage import (
    ReferenceImageTooLargeError,
    ReferenceImageUploadError,
    register_reference_image_upload,
)

router = APIRouter(
    prefix="/reference-images",
    tags=["Reference Images"],
)

logger = logging.getLogger(__name__)


@router.post(
    "",
    response_model=ReferenceImageUploadResponse,
    status_code=201,
)
async def upload_reference_image(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    session: Annotated[
        asyncpg.Record,
        Depends(get_authenticated_session),
    ],
) -> ReferenceImageUploadResponse:
    """Upload and register a reference image for the authenticated user."""

    try:
        validate_csrf(request, session)

        _, database_record = await register_reference_image_upload(
            file,
            pool=request.app.state.db_pool,
            user_id=session["user_id"],
            settings=request.app.state.settings,
        )

    except ReferenceImageTooLargeError as exc:
        raise HTTPException(
            status_code=413,
            detail=str(exc),
        ) from exc

    except ReferenceImageUploadError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Reference-image upload failed for user %s.",
            session["user_id"],
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process the reference-image upload.",
        ) from exc

    finally:
        await file.close()

    return ReferenceImageUploadResponse(
        image_id=database_record["id"],
        original_filename=database_record["original_filename"],
        mime_type=database_record["mime_type"],
        file_size_bytes=database_record["file_size_bytes"],
        checksum_sha256=database_record["checksum_sha256"].strip(),
        width=database_record["width"],
        height=database_record["height"],
        created_at=database_record["created_at"],
    )