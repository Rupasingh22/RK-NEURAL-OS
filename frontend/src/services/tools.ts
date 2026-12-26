import { apiRequest } from "./apiClient";

export interface ToolDescriptor {
  name: string;
  description: string;
  risk_level: "low" | "medium" | "high";
  requires_approval: boolean;
  reversible: boolean;
  timeout_seconds: number;
  example_input: Record<string, unknown>;
}

export interface ExecutionStepRecord {
  id: string;
  execution_id: string;
  user_id: string;
  step_order: number;
  tool_name: string;
  risk_level: string;
  status: string;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown> | null;
  error_message: string | null;
  action_hash: string;
  requires_approval: boolean;
  approved_at: string | null;
  decision_note: string | null;
  reversible: boolean;
  attempt_count: number;
  max_attempts: number;
  duration_ms: number | null;
  idempotency_key: string | null;
  created_at: string;
  updated_at: string;
}

export async function listTools(): Promise<ToolDescriptor[]> {
  return apiRequest<ToolDescriptor[]>("/tools");
}

export async function listExecutionSteps(
  executionId: string
): Promise<ExecutionStepRecord[]> {
  return apiRequest<ExecutionStepRecord[]>(`/executions/${executionId}/steps`);
}

export async function createExecutionStep(
  executionId: string,
  payload: {
    tool_name: string;
    input_payload: Record<string, unknown>;
    idempotency_key?: string;
  }
): Promise<ExecutionStepRecord> {
  return apiRequest<ExecutionStepRecord>(`/executions/${executionId}/steps`, {
    method: "POST",
    body: payload,
  });
}

export async function decideExecutionStep(
  executionId: string,
  stepId: string,
  decision: "approve" | "reject",
  expectedActionHash: string,
  note?: string
): Promise<ExecutionStepRecord> {
  return apiRequest<ExecutionStepRecord>(
    `/executions/${executionId}/steps/${stepId}/decide`,
    {
      method: "POST",
      body: {
        decision,
        expected_action_hash: expectedActionHash,
        note: note?.trim() || undefined,
      },
    }
  );
}

export async function runExecutionStep(
  executionId: string,
  stepId: string
): Promise<ExecutionStepRecord> {
  return apiRequest<ExecutionStepRecord>(
    `/executions/${executionId}/steps/${stepId}/run`,
    { method: "POST" }
  );
}

export async function rollbackExecutionStep(
  executionId: string,
  stepId: string
): Promise<ExecutionStepRecord> {
  return apiRequest<ExecutionStepRecord>(
    `/executions/${executionId}/steps/${stepId}/rollback`,
    { method: "POST" }
  );
}

export async function cancelExecutionStep(
  executionId: string,
  stepId: string
): Promise<ExecutionStepRecord> {
  return apiRequest<ExecutionStepRecord>(
    `/executions/${executionId}/steps/${stepId}/cancel`,
    { method: "POST" }
  );
}
