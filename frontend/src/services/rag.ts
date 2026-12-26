import { envConfig } from "../config/env";
import { ApiError, apiRequest, getStoredTokens } from "./apiClient";

export interface RagStatus {
  vector_backend: string;
  pgvector_available: boolean;
  pgvector_installed: boolean;
  pgvector_version: string | null;
  pgvector_note: string;
  embedding_provider: string;
  embedding_model: string | null;
  embedding_configured: boolean;
  supported_formats: string[];
  max_ingest_bytes: number;
  total_documents: number;
  indexed_documents: number;
  total_chunks: number;
  embedded_chunks: number;
}

export interface DocumentIngestResponse {
  document_id: string;
  title: string;
  file_name: string;
  category: string;
  collection_name: string;
  version: number;
  content_hash: string;
  duplicate_detected: boolean;
  indexing_status: string;
  indexing_error: string | null;
  chunk_count: number;
  embedded_chunk_count: number;
  embedding_model: string | null;
  vector_backend: string;
}

export interface RagCitationResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  file_name: string;
  category: string;
  collection_name: string;
  chunk_index: number;
  page_number?: number | null;
  section_title: string | null;
  snippet: string;
  score: number;
  keyword_score: number;
  semantic_score: number | null;
  token_count: number;
}

export interface RagSearchResponse {
  query: string;
  requested_mode: string;
  search_mode_used: string;
  vector_backend: string;
  latency_ms: number;
  total_chunks_scanned: number;
  results: RagCitationResult[];
  signals: {
    top_score?: number;
    uncertainty_flag?: boolean;
    contradiction_signal?: boolean;
    evidence_chunks_checked?: number;
  };
}

export interface EvalRunRecord {
  id: string;
  dataset_id: string;
  mode: string;
  top_k: number;
  total_cases: number;
  avg_precision: number;
  avg_recall: number;
  avg_relevance: number;
  avg_faithfulness: number;
  avg_citation_accuracy: number;
  avg_latency_ms: number;
  vector_backend: string;
  created_at: string;
}

export async function fetchRagStatus(): Promise<RagStatus> {
  return apiRequest<RagStatus>("/rag/status");
}

export async function ingestDocumentText(payload: {
  title: string;
  file_name: string;
  content: string;
  category: string;
  collection_name: string;
  tags?: string[];
}): Promise<DocumentIngestResponse> {
  return apiRequest<DocumentIngestResponse>("/documents/ingest", {
    method: "POST",
    body: payload,
  });
}

export async function reindexDocument(
  documentId: string
): Promise<DocumentIngestResponse> {
  return apiRequest<DocumentIngestResponse>(`/documents/${documentId}/reindex`, {
    method: "POST",
  });
}

export async function searchRag(payload: {
  query: string;
  mode?: "hybrid" | "keyword" | "semantic";
  top_k?: number;
  collection_name?: string;
}): Promise<RagSearchResponse> {
  return apiRequest<RagSearchResponse>("/rag/search", {
    method: "POST",
    body: payload,
  });
}

export async function listEvalRuns(): Promise<EvalRunRecord[]> {
  return apiRequest<EvalRunRecord[]>("/eval/runs");
}

export async function listRagCollections(): Promise<string[]> {
  return apiRequest<string[]>("/rag/collections");
}

export async function uploadDocumentFile(payload: {
  file: File;
  title?: string;
  category: string;
  collection_name: string;
  tags?: string[];
}): Promise<DocumentIngestResponse> {
  const { accessToken } = getStoredTokens();
  const form = new FormData();
  form.append("file", payload.file);
  if (payload.title) form.append("title", payload.title);
  form.append("category", payload.category);
  form.append("collection_name", payload.collection_name);
  if (payload.tags && payload.tags.length > 0) {
    form.append("tags", payload.tags.join(","));
  }

  const response = await fetch(`${envConfig.apiBaseUrl}/api/v1/documents/upload`, {
    method: "POST",
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    body: form,
  });

  if (!response.ok) {
    let message = `Upload failed (${response.status})`;
    let code = "upload_error";
    try {
      const errJson = (await response.json()) as { detail?: string; code?: string };
      if (typeof errJson.detail === "string") message = errJson.detail;
      if (typeof errJson.code === "string") code = errJson.code;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(message, response.status, code);
  }

  return (await response.json()) as DocumentIngestResponse;
}
