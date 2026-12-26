export interface SystemPromptPreset {
  id: string;
  name: string;
  description: string;
  system_prompt: string;
  default_temperature: number;
}

export interface AIMessageRecord {
  id: string;
  conversation_id: string;
  role: "system" | "user" | "assistant";
  content: string;
  provider: string | null;
  model: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number;
  status: string;
  error_message: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AIConversationRecord {
  id: string;
  user_id: string;
  task_id: string | null;
  title: string;
  preset_id: string | null;
  provider: string;
  model: string;
  system_prompt: string;
  temperature: number;
  max_tokens: number;
  total_tokens: number;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface AIConversationDetail extends AIConversationRecord {
  messages: AIMessageRecord[];
}

export interface AIConversationListResponse {
  items: AIConversationRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface CreateConversationPayload {
  title?: string;
  preset_id?: string;
  provider?: string;
  model?: string;
  system_prompt?: string;
  temperature?: number;
  max_tokens?: number;
}

export interface UpdateConversationPayload {
  title?: string;
  preset_id?: string;
  provider?: string;
  model?: string;
  system_prompt?: string;
  temperature?: number;
  max_tokens?: number;
}

import type { RagCitationResult } from "../services/rag";

export interface RagMetaPayload {
  use_rag: boolean;
  search_mode_used: string;
  collection_name?: string | null;
  token_budget: number;
  used_tokens: number;
  truncated: boolean;
  citations: RagCitationResult[];
}

export interface StreamHandlers {
  onUserMessage?: (msg: AIMessageRecord) => void;
  onCitations?: (meta: RagMetaPayload) => void;
  onStart?: (meta: {
    assistant_message_id: string;
    conversation_id: string;
    provider: string;
    model: string;
    title: string;
  }) => void;
  onDelta?: (delta: string) => void;
  onDone?: (payload: {
    assistant_message: AIMessageRecord;
    conversation: AIConversationRecord;
  }) => void;
  onError?: (err: { code: string; message: string }) => void;
}
