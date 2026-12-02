from typing import Literal

from pydantic import BaseModel, Field

ProviderName = Literal["groq", "ollama", "openai"]


class ProviderModel(BaseModel):
    provider: ProviderName
    model_id: str
    display_name: str
    owned_by: str | None = None

    capabilities: list[str] = Field(default_factory=list)

    supports_research: bool = False
    disabled_reason: str | None = None

    available: bool = True
    preview: bool = False

    context_window: int | None = Field(default=None, gt=0)
    size_bytes: int | None = Field(default=None, gt=0)
    modified_at: str | None = None


class ProviderCatalogue(BaseModel):
    provider: ProviderName
    configured: bool
    available: bool

    models: list[ProviderModel] = Field(default_factory=list)
    error: str | None = None


class ModelCatalogueResponse(BaseModel):
    default_provider: ProviderName
    default_model: str

    providers: list[ProviderCatalogue]