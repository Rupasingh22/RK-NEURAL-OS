import { apiRequest } from "./apiClient";
import type {
  AgentMessageRecord,
  ApprovalCheckpointRecord,
  ExecutionLogRecord,
  PaginatedResponse,
  TaskExecutionRecord,
} from "../types/platform";

export async function listExecutions(params?: {
  task_id?: string;
  status?: string;
  limit?: number;
}): Promise<PaginatedResponse<TaskExecutionRecord>> {
  const query = new URLSearchParams();
  if (params?.task_id) query.set("task_id", params.task_id);
  if (params?.status) query.set("status", params.status);
  query.set("limit", String(params?.limit ?? 50));
  return apiRequest<PaginatedResponse<TaskExecutionRecord>>(
    `/executions?${query.toString()}`
  );
}

export async function listExecutionLogs(
  executionId: string
): Promise<PaginatedResponse<ExecutionLogRecord>> {
  return apiRequest<PaginatedResponse<ExecutionLogRecord>>(
    `/executions/${executionId}/logs?limit=100`
  );
}

export async function listExecutionMessages(
  executionId: string
): Promise<PaginatedResponse<AgentMessageRecord>> {
  return apiRequest<PaginatedResponse<AgentMessageRecord>>(
    `/executions/${executionId}/messages?limit=100`
  );
}

export async function listExecutionCheckpoints(
  executionId: string
): Promise<PaginatedResponse<ApprovalCheckpointRecord>> {
  return apiRequest<PaginatedResponse<ApprovalCheckpointRecord>>(
    `/executions/${executionId}/checkpoints?limit=50`
  );
}

export async function listAllCheckpoints(params?: {
  status?: string;
}): Promise<PaginatedResponse<ApprovalCheckpointRecord>> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  query.set("limit", "50");
  return apiRequest<PaginatedResponse<ApprovalCheckpointRecord>>(
    `/checkpoints?${query.toString()}`
  );
}

export async function decideCheckpoint(
  executionId: string,
  checkpointId: string,
  decision: "approve" | "reject",
  note?: string
): Promise<ApprovalCheckpointRecord> {
  return apiRequest<ApprovalCheckpointRecord>(
    `/executions/${executionId}/checkpoints/${checkpointId}/decide`,
    {
      method: "POST",
      body: { decision, note: note?.trim() || undefined },
    }
  );
}

export async function cancelExecution(
  executionId: string
): Promise<TaskExecutionRecord> {
  return apiRequest<TaskExecutionRecord>(`/executions/${executionId}/cancel`, {
    method: "POST",
  });
}

export async function retryExecution(
  executionId: string
): Promise<TaskExecutionRecord> {
  return apiRequest<TaskExecutionRecord>(`/executions/${executionId}/retry`, {
    method: "POST",
  });
}
