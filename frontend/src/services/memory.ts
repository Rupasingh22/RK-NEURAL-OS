import { apiRequest } from "./apiClient";
import type {
  MemoryImportance,
  MemoryRecord,
  MemoryTier,
  PaginatedResponse,
} from "../types/platform";

export interface CreateMemoryPayload {
  tier: MemoryTier;
  memory_key: string;
  content: string;
  source?: string;
  importance?: MemoryImportance;
  pinned?: boolean;
  ttl_label?: string;
}

export interface UpdateMemoryPayload {
  memory_key?: string;
  content?: string;
  importance?: MemoryImportance;
  pinned?: boolean;
  ttl_label?: string;
}

export async function listMemories(params?: {
  tier?: MemoryTier;
  search?: string;
  limit?: number;
}): Promise<PaginatedResponse<MemoryRecord>> {
  const query = new URLSearchParams();
  if (params?.tier) query.set("tier", params.tier);
  if (params?.search) query.set("search", params.search);
  query.set("limit", String(params?.limit ?? 100));
  return apiRequest<PaginatedResponse<MemoryRecord>>(
    `/memory?${query.toString()}`
  );
}

export async function createMemory(
  payload: CreateMemoryPayload
): Promise<MemoryRecord> {
  return apiRequest<MemoryRecord>("/memory", {
    method: "POST",
    body: payload,
  });
}

export async function updateMemory(
  memoryId: string,
  payload: UpdateMemoryPayload
): Promise<MemoryRecord> {
  return apiRequest<MemoryRecord>(`/memory/${memoryId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function deleteMemory(memoryId: string): Promise<void> {
  return apiRequest<void>(`/memory/${memoryId}`, { method: "DELETE" });
}
