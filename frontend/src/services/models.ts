import { apiRequest } from "./api";

export type ModelProvider = "groq" | "ollama" | "openai";

export interface ProviderModel {
  provider: ModelProvider;
  model_id: string;
  display_name: string;
  owned_by: string | null;
  capabilities: string[];
  supports_research: boolean;
  disabled_reason: string | null;
  available: boolean;
  preview: boolean;
  context_window: number | null;
  size_bytes: number | null;
  modified_at: string | null;
}

export interface ProviderCatalogue {
  provider: ModelProvider;
  configured: boolean;
  available: boolean;
  models: ProviderModel[];
  error: string | null;
}

export interface ModelCatalogueResponse {
  default_provider: ModelProvider;
  default_model: string;
  providers: ProviderCatalogue[];
}

export const modelsApi = {
  list: (): Promise<ModelCatalogueResponse> =>
    apiRequest<ModelCatalogueResponse>("/models"),
};
