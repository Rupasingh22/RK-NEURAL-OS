import { apiRequest } from "./apiClient";
import type {
  PaginatedResponse,
  TaskExecutionRecord,
  TaskPriority,
  TaskRecord,
  TaskStatus,
} from "../types/platform";

export interface CreateTaskPayload {
  title: string;
  description: string;
  priority: TaskPriority;
  assigned_agent_id?: string | null;
  status?: "queued" | "draft";
}

export interface UpdateTaskPayload {
  title?: string;
  description?: string;
  priority?: TaskPriority;
  status?: TaskStatus;
  assigned_agent_id?: string | null;
  stage_summary?: string;
  progress?: number;
}

export async function listTasks(params?: {
  status?: string;
  priority?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<PaginatedResponse<TaskRecord>> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  if (params?.priority) query.set("priority", params.priority);
  if (params?.search) query.set("search", params.search);
  query.set("limit", String(params?.limit ?? 50));
  query.set("offset", String(params?.offset ?? 0));
  return apiRequest<PaginatedResponse<TaskRecord>>(`/tasks?${query.toString()}`);
}

export async function createTask(payload: CreateTaskPayload): Promise<TaskRecord> {
  return apiRequest<TaskRecord>("/tasks", {
    method: "POST",
    body: payload,
  });
}

export async function updateTask(
  taskId: string,
  payload: UpdateTaskPayload
): Promise<TaskRecord> {
  return apiRequest<TaskRecord>(`/tasks/${taskId}`, {
    method: "PATCH",
    body: payload,
  });
}

export async function deleteTask(taskId: string): Promise<void> {
  return apiRequest<void>(`/tasks/${taskId}`, { method: "DELETE" });
}

export interface ExecuteTaskPayload {
  provider?: string;
  model?: string;
  require_verification_gate?: boolean;
  max_agent_hops?: number;
  max_revisions?: number;
}

export async function executeTask(
  taskId: string,
  payload?: ExecuteTaskPayload
): Promise<TaskExecutionRecord> {
  return apiRequest<TaskExecutionRecord>(`/tasks/${taskId}/execute`, {
    method: "POST",
    body: payload ?? {},
  });
}
