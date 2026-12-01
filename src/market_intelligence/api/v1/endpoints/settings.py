"""Authenticated user settings endpoints."""

from typing import Annotated
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request, status

from market_intelligence.api.v1.dependencies import get_authenticated_session, validate_csrf
from market_intelligence.db.repositories.user_settings import (
    delete_provider_credential,
    get_provider_credentials,
    upsert_provider_credential,
)
from market_intelligence.schemas.user_settings import (
    ProviderKeysResponse,
    ProviderKeyStatus,
    ProviderKeyUpdateRequest,
)
from market_intelligence.services.user_secrets import encrypt_provider_key

router = APIRouter(prefix="/settings", tags=["User settings"])


def _user_id(session: asyncpg.Record) -> UUID:
    return session["user_id"]


@router.get("/provider-keys", response_model=ProviderKeysResponse)
async def list_provider_keys(
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> ProviderKeysResponse:
    records = await get_provider_credentials(request.app.state.db_pool, _user_id(session))
    statuses = {
        record["provider"]: ProviderKeyStatus(
            configured=True,
            key_hint=f"••••{record['key_hint']}",
        )
        for record in records
    }
    return ProviderKeysResponse(
        groq=statuses.get("groq", ProviderKeyStatus(configured=False)),
        openai=statuses.get("openai", ProviderKeyStatus(configured=False)),
    )


@router.put("/provider-keys/{provider}", response_model=ProviderKeyStatus)
async def save_provider_key(
    provider: str,
    payload: ProviderKeyUpdateRequest,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> ProviderKeyStatus:
    validate_csrf(request, session)
    if provider not in {"groq", "openai"}:
        raise HTTPException(status_code=404, detail="Unsupported provider.")
    api_key = payload.api_key.strip()
    if len(api_key) < 12 or any(character.isspace() for character in api_key):
        raise HTTPException(status_code=422, detail="Enter a valid API key.")
    settings = request.app.state.settings
    try:
        encrypted = encrypt_provider_key(settings, api_key)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Secure credential storage is unavailable.",
        ) from exc
    await upsert_provider_credential(
        request.app.state.db_pool, _user_id(session), provider, encrypted, api_key[-4:]
    )
    return ProviderKeyStatus(configured=True, key_hint=f"••••{api_key[-4:]}")


@router.delete("/provider-keys/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_provider_key(
    provider: str,
    request: Request,
    session: Annotated[asyncpg.Record, Depends(get_authenticated_session)],
) -> None:
    validate_csrf(request, session)
    if provider not in {"groq", "openai"}:
        raise HTTPException(status_code=404, detail="Unsupported provider.")
    await delete_provider_credential(request.app.state.db_pool, _user_id(session), provider)
