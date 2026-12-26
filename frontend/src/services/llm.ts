import { apiRequest } from "./apiClient";
import type { LLMProvidersResponse, LLMTestResponse } from "../types/platform";

export async function fetchLlmProviders(): Promise<LLMProvidersResponse> {
  return apiRequest<LLMProvidersResponse>("/llm/providers");
}

export async function testLlmConnection(payload?: {
  provider?: string;
  model?: string;
  prompt?: string;
}): Promise<LLMTestResponse> {
  return apiRequest<LLMTestResponse>("/llm/test", {
    method: "POST",
    body: payload ?? {},
  });
}
