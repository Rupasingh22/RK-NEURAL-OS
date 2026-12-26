import { apiRequest } from "./apiClient";
import type {
  AgentRecord,
  AgentStatus,
  PaginatedResponse,
  ToolAccessConfig,
} from "../types/platform";

export interface UpdateAgentConfigurationPayload {
  model_slot?: string;
  temperature?: number;
  max_tokens?: number;
  concurrency_limit?: number;
  tool_access?: ToolAccessConfig;
}

export async function listAgents(): Promise<PaginatedResponse<AgentRecord>> {
  return apiRequest<PaginatedResponse<AgentRecord>>("/agents?limit=50");
}

export async function updateAgentConfiguration(
  agentId: string,
  payload: UpdateAgentConfigurationPayload
): Promise<AgentRecord> {
  return apiRequest<AgentRecord>(`/agents/${agentId}/configuration`, {
    method: "PATCH",
    body: payload,
  });
}

export async function updateAgentStatus(
  agentId: string,
  enabled: boolean,
  status?: AgentStatus
): Promise<AgentRecord> {
  return apiRequest<AgentRecord>(`/agents/${agentId}/status`, {
    method: "PATCH",
    body: { enabled, status },
  });
}
