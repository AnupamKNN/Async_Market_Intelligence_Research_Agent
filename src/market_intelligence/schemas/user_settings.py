"""Schemas for user-managed provider credentials."""

from typing import Literal

from pydantic import BaseModel, Field

ProviderCredentialName = Literal["groq", "openai"]


class ProviderKeyUpdateRequest(BaseModel):
    api_key: str = Field(min_length=12, max_length=500)


class ProviderKeyStatus(BaseModel):
    configured: bool
    key_hint: str | None = None


class ProviderKeysResponse(BaseModel):
    groq: ProviderKeyStatus
    openai: ProviderKeyStatus
