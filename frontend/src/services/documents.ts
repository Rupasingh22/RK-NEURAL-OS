import { apiRequest } from "./apiClient";
import type { DocumentRecord, PaginatedResponse } from "../types/platform";

export interface CreateDocumentPayload {
  title: string;
  file_name: string;
  category: string;
  mime_type?: string;
  size_bytes: number;
  indexed_chunks?: number;
  summary?: string;
  tags?: string[];
}

export async function listDocuments(params?: {
  category?: string;
  search?: string;
  limit?: number;
}): Promise<PaginatedResponse<DocumentRecord>> {
  const query = new URLSearchParams();
  if (params?.category && params.category !== "All") {
    query.set("category", params.category);
  }
  if (params?.search) query.set("search", params.search);
  query.set("limit", String(params?.limit ?? 50));
  return apiRequest<PaginatedResponse<DocumentRecord>>(
    `/documents?${query.toString()}`
  );
}

export async function createDocument(
  payload: CreateDocumentPayload
): Promise<DocumentRecord> {
  return apiRequest<DocumentRecord>("/documents", {
    method: "POST",
    body: payload,
  });
}

export async function deleteDocument(documentId: string): Promise<void> {
  return apiRequest<void>(`/documents/${documentId}`, { method: "DELETE" });
}
