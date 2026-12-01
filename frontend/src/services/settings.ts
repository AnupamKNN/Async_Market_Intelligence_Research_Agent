import { apiRequest } from "./api";

export type ProviderCredential = "groq" | "openai";

export interface ProviderKeyStatus {
  configured: boolean;
  key_hint: string | null;
}

export interface ProviderKeysResponse {
  groq: ProviderKeyStatus;
  openai: ProviderKeyStatus;
}

export const settingsApi = {
  providerKeys: () => apiRequest<ProviderKeysResponse>("/settings/provider-keys"),
  saveProviderKey: (provider: ProviderCredential, api_key: string) =>
    apiRequest<ProviderKeyStatus>(`/settings/provider-keys/${provider}`, {
      method: "PUT",
      body: { api_key },
    }),
  removeProviderKey: (provider: ProviderCredential) =>
    apiRequest<void>(`/settings/provider-keys/${provider}`, {
      method: "DELETE",
    }),
};
