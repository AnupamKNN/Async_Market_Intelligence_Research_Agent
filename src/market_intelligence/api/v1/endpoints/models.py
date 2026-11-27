"""Model catalogue API endpoints."""

import logging
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request

from market_intelligence.api.v1.dependencies import (
    get_authenticated_session,
)
from market_intelligence.schemas.model_catalogue import (
    ModelCatalogueResponse,
)
from market_intelligence.services.model_catalogue import (
    get_model_catalogue,
)

router = APIRouter(
    prefix="/models",
    tags=["Models"],
)

logger = logging.getLogger(__name__)


@router.get(
    "",
    response_model=ModelCatalogueResponse,
)
async def list_available_models(
    request: Request,
    session: Annotated[
        asyncpg.Record,
        Depends(get_authenticated_session),
    ],
) -> ModelCatalogueResponse:
    """List available models across configured providers."""

    try:
        return await get_model_catalogue(
            request.app.state.settings,
        )

    except Exception as exc:
        logger.exception(
            "Model catalogue retrieval failed for user %s.",
            session["user_id"],
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the model catalogue.",
        ) from exc