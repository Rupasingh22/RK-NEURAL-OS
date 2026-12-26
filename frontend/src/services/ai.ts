import { envConfig } from "../config/env";
import { ApiError, apiRequest, getStoredTokens } from "./apiClient";
import type {
  AIConversationDetail,
  AIConversationListResponse,
  AIConversationRecord,
  CreateConversationPayload,
  StreamHandlers,
  SystemPromptPreset,
  UpdateConversationPayload,
} from "../types/ai";

export async function fetchPromptPresets(): Promise<SystemPromptPreset[]> {
  return apiRequest<SystemPromptPreset[]>("/ai/presets");
}

export async function fetchConversations(
  limit = 30,
  offset = 0
): Promise<AIConversationListResponse> {
  return apiRequest<AIConversationListResponse>(
    `/ai/conversations?limit=${limit}&offset=${offset}`
  );
}

export async function fetchConversationDetail(
  conversationId: string
): Promise<AIConversationDetail> {
  return apiRequest<AIConversationDetail>(`/ai/conversations/${conversationId}`);
}

export async function createConversation(
  payload: CreateConversationPayload = {}
): Promise<AIConversationRecord> {
  return apiRequest<AIConversationRecord>("/ai/conversations", {
    method: "POST",
    body: payload,
  });
}

export async function updateConversation(
  conversationId: string,
  payload: UpdateConversationPayload
): Promise<AIConversationRecord> {
  return apiRequest<AIConversationRecord>(`/ai/conversations/${conversationId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function deleteConversation(
  conversationId: string
): Promise<void> {
  await apiRequest<void>(`/ai/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

export async function streamConversationMessage(
  conversationId: string,
  payload: {
    content: string;
    provider?: string;
    model?: string;
    temperature?: number;
    max_tokens?: number;
    max_context_messages?: number;
    use_rag?: boolean;
    collection_name?: string;
    rag_top_k?: number;
    rag_token_budget?: number;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const { accessToken } = getStoredTokens();
  const url = `${envConfig.apiBaseUrl}/api/v1/ai/conversations/${conversationId}/stream`;

  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    let message = `Streaming request failed (${response.status})`;
    let code = "stream_http_error";
    try {
      const errJson = (await response.json()) as {
        detail?: string;
        code?: string;
      };
      if (typeof errJson.detail === "string") message = errJson.detail;
      if (typeof errJson.code === "string") code = errJson.code;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(message, response.status, code);
  }

  if (!response.body) {
    throw new ApiError("Response body is empty", 502, "empty_stream");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const processBlock = (rawBlock: string) => {
    const lines = rawBlock.split("\n");
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const rawData = dataLines.join("\n");
    let parsed: unknown;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      return;
    }

    if (eventName === "user_message") {
      handlers.onUserMessage?.(parsed as Parameters<NonNullable<StreamHandlers["onUserMessage"]>>[0]);
    } else if (eventName === "citations") {
      handlers.onCitations?.(parsed as Parameters<NonNullable<StreamHandlers["onCitations"]>>[0]);
    } else if (eventName === "start") {
      handlers.onStart?.(parsed as Parameters<NonNullable<StreamHandlers["onStart"]>>[0]);
    } else if (eventName === "delta") {
      const d = (parsed as { delta?: string }).delta ?? "";
      if (d) handlers.onDelta?.(d);
    } else if (eventName === "done") {
      handlers.onDone?.(parsed as Parameters<NonNullable<StreamHandlers["onDone"]>>[0]);
    } else if (eventName === "error") {
      handlers.onError?.(parsed as Parameters<NonNullable<StreamHandlers["onError"]>>[0]);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let separatorIndex = buffer.indexOf("\n\n");
    while (separatorIndex !== -1) {
      const block = buffer.slice(0, separatorIndex).trim();
      buffer = buffer.slice(separatorIndex + 2);
      if (block && !block.startsWith(":")) {
        processBlock(block);
      }
      separatorIndex = buffer.indexOf("\n\n");
    }
  }
}
