export type AgentRoleId =
  | "planner"
  | "research"
  | "analysis"
  | "writer"
  | "verification";

export type AgentStatus = "active" | "idle" | "standby" | "running";
export type TaskPriority = "low" | "normal" | "high" | "critical";
export type TaskStatus =
  | "queued"
  | "draft"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type KnowledgeCategory =
  | "Architecture"
  | "Research"
  | "Specifications"
  | "Runbooks"
  | "Datasets";

export type MemoryTier = "short_term" | "long_term";
export type MemoryImportance = "low" | "medium" | "high";
export type AccentTheme = "blue" | "violet" | "cyan";

export interface UserPreferences {
  workspace_name: string;
  default_priority: TaskPriority;
  telemetry_mode: "strict-local" | "standard";
  accent_theme: AccentTheme;
  compact_density: boolean;
  glass_effects: boolean;
  reduced_motion: boolean;
  default_provider_slot: string;
  default_model_slot: string;
  max_agent_hops: number;
  require_verification_gate: boolean;
  strict_schema_validation: boolean;
  health_poll_seconds: number;
  log_retention_days: number;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  organization: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  preferences: UserPreferences | null;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface AuthSession {
  user: UserProfile;
  tokens: TokenPair;
}

export interface ToolAccessConfig {
  knowledge_search: boolean;
  memory_read_write: boolean;
  code_sandbox: boolean;
  external_connectors: boolean;
}

export interface AgentConfiguration {
  id: string;
  agent_id: string;
  model_slot: string;
  temperature: number;
  max_tokens: number;
  concurrency_limit: number;
  tool_access: ToolAccessConfig;
  updated_at: string;
}

export interface AgentRecord {
  id: string;
  role_key: AgentRoleId | string;
  codename: string;
  name: string;
  role_title: string;
  description: string;
  status: AgentStatus;
  enabled: boolean;
  capabilities: string[];
  configuration: AgentConfiguration | null;
  created_at: string;
  updated_at: string;
}

export interface TaskRecord {
  id: string;
  user_id: string;
  assigned_agent_id: string | null;
  title: string;
  description: string;
  priority: TaskPriority;
  status: TaskStatus;
  stage_summary: string;
  progress: number;
  result_summary?: string | null;
  final_output?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentRecord {
  id: string;
  user_id: string;
  title: string;
  file_name: string;
  category: KnowledgeCategory | string;
  mime_type: string;
  size_bytes: number;
  indexed_chunks: number;
  summary: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface MemoryRecord {
  id: string;
  user_id: string;
  task_id?: string | null;
  tier: MemoryTier;
  scope?: "global" | "task" | "shared";
  version?: number;
  memory_key: string;
  content: string;
  source: string;
  importance: MemoryImportance;
  pinned: boolean;
  ttl_label: string;
  created_at: string;
  updated_at: string;
}

export interface TaskExecutionRecord {
  id: string;
  task_id: string;
  user_id: string;
  agent_id: string | null;
  status: string;
  stage_name: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_message: string | null;
  provider?: string | null;
  model?: string | null;
  hop_count?: number;
  retry_count?: number;
  total_tokens?: number;
  cancel_requested?: boolean;
  current_node?: string | null;
  output_payload?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface AgentMessageRecord {
  id: string;
  execution_id: string;
  task_id: string;
  from_agent_id: string | null;
  to_agent_id: string | null;
  from_codename: string;
  to_codename: string;
  message_type: string;
  stage_name: string;
  content: string;
  payload: Record<string, unknown>;
  idempotency_key?: string | null;
  correlation_id?: string | null;
  delivery_status?: string;
  created_at: string;
}

export interface ApprovalCheckpointRecord {
  id: string;
  execution_id: string;
  task_id: string;
  checkpoint_key: string;
  stage_name: string;
  action_type: string;
  title: string;
  summary: string;
  proposed_payload: Record<string, unknown>;
  status: "pending" | "approved" | "rejected";
  decision_note: string | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LLMProviderStatus {
  id: string;
  label: string;
  configured: boolean;
  requires_api_key: boolean;
  env_var_hint: string;
  default_model: string;
  base_url: string | null;
}

export interface LLMProvidersResponse {
  ready: boolean;
  active_provider: string | null;
  active_model: string | null;
  providers: LLMProviderStatus[];
}

export interface LLMTestResponse {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number;
  total_tokens: number;
  reply_preview: string;
}

export interface ExecutionLogRecord {
  id: string;
  execution_id: string;
  level: string;
  component: string;
  message: string;
  detail: string | null;
  created_at: string;
}

export interface AnalyticsOverview {
  total_agents: number;
  enabled_agents: number;
  total_tasks: number;
  active_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  total_documents: number;
  total_memories: number;
  total_executions: number;
}

export interface StatusBreakdownItem {
  key: string;
  count: number;
}

export interface TaskAnalytics {
  total_tasks: number;
  by_status: StatusBreakdownItem[];
  by_priority: StatusBreakdownItem[];
}

export interface AgentAnalyticsItem {
  agent_id: string;
  codename: string;
  name: string;
  enabled: boolean;
  status: string;
  assigned_tasks: number;
  executions_count: number;
}

export interface AgentAnalytics {
  total_agents: number;
  agents: AgentAnalyticsItem[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
