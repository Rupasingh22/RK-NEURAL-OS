import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  listAgents,
  updateAgentConfiguration,
  updateAgentStatus,
  type UpdateAgentConfigurationPayload,
} from "../services/agents";
import {
  fetchAgentAnalytics,
  fetchAnalyticsOverview,
  fetchTaskAnalytics,
} from "../services/analytics";
import {
  clearStoredTokens,
  getStoredTokens,
  registerUnauthorizedHandler,
} from "../services/apiClient";
import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  type LoginPayload,
  type RegisterPayload,
} from "../services/auth";
import {
  createDocument,
  deleteDocument,
  listDocuments,
  type CreateDocumentPayload,
} from "../services/documents";
import {
  cancelExecution,
  decideCheckpoint,
  listAllCheckpoints,
  listExecutionLogs,
  listExecutionMessages,
  listExecutions,
  retryExecution,
} from "../services/executions";
import { fetchBackendHealth } from "../services/health";
import { fetchLlmProviders } from "../services/llm";
import {
  createMemory,
  deleteMemory,
  listMemories,
  updateMemory,
  type CreateMemoryPayload,
  type UpdateMemoryPayload,
} from "../services/memory";
import {
  createTask,
  deleteTask,
  executeTask,
  listTasks,
  updateTask,
  type CreateTaskPayload,
  type ExecuteTaskPayload,
  type UpdateTaskPayload,
} from "../services/tasks";
import {
  deleteUserAccount,
  updateUserProfile,
  type UpdateUserProfilePayload,
} from "../services/users";
import type {
  AgentAnalytics,
  AgentMessageRecord,
  AgentRecord,
  AgentStatus,
  AnalyticsOverview,
  ApprovalCheckpointRecord,
  DocumentRecord,
  ExecutionLogRecord,
  LLMProvidersResponse,
  MemoryRecord,
  TaskAnalytics,
  TaskExecutionRecord,
  TaskRecord,
  UserPreferences,
  UserProfile,
} from "../types/platform";
import type { BackendConnectionState } from "../types/system";

type AuthStatus = "initializing" | "authenticated" | "unauthenticated";

const DEFAULT_PREFERENCES: UserPreferences = {
  workspace_name: "RK-NEURAL OS",
  default_priority: "normal",
  telemetry_mode: "strict-local",
  accent_theme: "blue",
  compact_density: false,
  glass_effects: true,
  reduced_motion: false,
  default_provider_slot: "Unconfigured (Staged for Phase 4)",
  default_model_slot: "LangGraph Orchestrator Pending",
  max_agent_hops: 8,
  require_verification_gate: true,
  strict_schema_validation: true,
  health_poll_seconds: 30,
  log_retention_days: 30,
};

interface PlatformContextValue {
  healthState: BackendConnectionState;
  refreshHealth: () => void;
  authStatus: AuthStatus;
  user: UserProfile | null;
  preferences: UserPreferences;
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  updateProfile: (payload: UpdateUserProfilePayload) => Promise<UserProfile>;
  deleteAccount: () => Promise<void>;
  dataLoading: boolean;
  dataError: string | null;
  refreshAllData: () => Promise<void>;
  agents: AgentRecord[];
  saveAgentConfig: (
    agentId: string,
    payload: UpdateAgentConfigurationPayload
  ) => Promise<AgentRecord>;
  toggleAgentStatus: (
    agentId: string,
    enabled: boolean,
    status?: AgentStatus
  ) => Promise<AgentRecord>;
  tasks: TaskRecord[];
  submitTask: (payload: CreateTaskPayload) => Promise<TaskRecord>;
  editTask: (taskId: string, payload: UpdateTaskPayload) => Promise<TaskRecord>;
  removeTask: (taskId: string) => Promise<void>;
  documents: DocumentRecord[];
  createDocumentMeta: (payload: CreateDocumentPayload) => Promise<DocumentRecord>;
  removeDocument: (documentId: string) => Promise<void>;
  memories: MemoryRecord[];
  addMemory: (payload: CreateMemoryPayload) => Promise<MemoryRecord>;
  editMemory: (
    memoryId: string,
    payload: UpdateMemoryPayload
  ) => Promise<MemoryRecord>;
  removeMemory: (memoryId: string) => Promise<void>;
  executions: TaskExecutionRecord[];
  executionLogs: ExecutionLogRecord[];
  executionMessages: AgentMessageRecord[];
  checkpoints: ApprovalCheckpointRecord[];
  llmStatus: LLMProvidersResponse | null;
  refreshLlmStatus: () => Promise<void>;
  executeTaskById: (
    taskId: string,
    payload?: ExecuteTaskPayload
  ) => Promise<TaskExecutionRecord>;
  cancelExecutionById: (executionId: string) => Promise<TaskExecutionRecord>;
  retryExecutionById: (executionId: string) => Promise<TaskExecutionRecord>;
  decideCheckpointById: (
    executionId: string,
    checkpointId: string,
    decision: "approve" | "reject",
    note?: string
  ) => Promise<ApprovalCheckpointRecord>;
  loadLogsForExecution: (executionId: string) => Promise<void>;
  analyticsOverview: AnalyticsOverview | null;
  taskAnalytics: TaskAnalytics | null;
  agentAnalytics: AgentAnalytics | null;
}

const PlatformContext = createContext<PlatformContextValue | null>(null);

function formatClockNow(): string {
  return new Date().toISOString().slice(11, 23);
}

export function PlatformProvider({ children }: { children: ReactNode }) {
  const [healthState, setHealthState] = useState<BackendConnectionState>({
    kind: "loading",
  });
  const [authStatus, setAuthStatus] = useState<AuthStatus>("initializing");
  const [user, setUser] = useState<UserProfile | null>(null);
  const [dataLoading, setDataLoading] = useState(false);
  const [dataError, setDataError] = useState<string | null>(null);

  const [agents, setAgents] = useState<AgentRecord[]>([]);
  const [tasks, setTasks] = useState<TaskRecord[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [executions, setExecutions] = useState<TaskExecutionRecord[]>([]);
  const [executionLogs, setExecutionLogs] = useState<ExecutionLogRecord[]>([]);
  const [executionMessages, setExecutionMessages] = useState<AgentMessageRecord[]>([]);
  const [checkpoints, setCheckpoints] = useState<ApprovalCheckpointRecord[]>([]);
  const [llmStatus, setLlmStatus] = useState<LLMProvidersResponse | null>(null);
  const [analyticsOverview, setAnalyticsOverview] =
    useState<AnalyticsOverview | null>(null);
  const [taskAnalytics, setTaskAnalytics] = useState<TaskAnalytics | null>(null);
  const [agentAnalytics, setAgentAnalytics] = useState<AgentAnalytics | null>(
    null
  );

  const preferences = user?.preferences ?? DEFAULT_PREFERENCES;

  const checkHealth = useCallback(async (signal?: AbortSignal) => {
    setHealthState((prev) =>
      prev.kind === "connected" ? prev : { kind: "loading" }
    );
    try {
      const data = await fetchBackendHealth(signal);
      setHealthState({
        kind: "connected",
        data,
        checkedAt: formatClockNow(),
      });
    } catch (error: unknown) {
      if (signal?.aborted) return;
      const message =
        error instanceof Error
          ? error.message
          : "Unable to connect to FastAPI backend";
      setHealthState({
        kind: "error",
        message,
        checkedAt: formatClockNow(),
      });
    }
  }, []);

  const refreshHealth = useCallback(() => {
    void checkHealth();
  }, [checkHealth]);

  const resetAuthenticatedState = useCallback(() => {
    clearStoredTokens();
    setUser(null);
    setAuthStatus("unauthenticated");
    setAgents([]);
    setTasks([]);
    setDocuments([]);
    setMemories([]);
    setExecutions([]);
    setExecutionLogs([]);
    setExecutionMessages([]);
    setCheckpoints([]);
    setLlmStatus(null);
    setAnalyticsOverview(null);
    setTaskAnalytics(null);
    setAgentAnalytics(null);
    setDataError(null);
  }, []);

  const refreshAnalyticsAndExecutions = useCallback(async () => {
    const [execRes, cpRes, overviewRes, taskAnaRes, agentAnaRes] = await Promise.all([
      listExecutions({ limit: 50 }),
      listAllCheckpoints(),
      fetchAnalyticsOverview(),
      fetchTaskAnalytics(),
      fetchAgentAnalytics(),
    ]);
    setExecutions(execRes.items);
    setCheckpoints(cpRes.items);
    setAnalyticsOverview(overviewRes);
    setTaskAnalytics(taskAnaRes);
    setAgentAnalytics(agentAnaRes);

    if (execRes.items.length > 0) {
      const [logsRes, msgsRes] = await Promise.all([
        listExecutionLogs(execRes.items[0].id),
        listExecutionMessages(execRes.items[0].id),
      ]);
      setExecutionLogs(logsRes.items);
      setExecutionMessages(msgsRes.items);
    } else {
      setExecutionLogs([]);
      setExecutionMessages([]);
    }
  }, []);

  const refreshLlmStatus = useCallback(async () => {
    try {
      const status = await fetchLlmProviders();
      setLlmStatus(status);
    } catch {
      // ignore when unauthenticated
    }
  }, []);

  const refreshAllData = useCallback(async () => {
    setDataLoading(true);
    setDataError(null);
    try {
      const [
        agentsRes,
        tasksRes,
        docsRes,
        memRes,
        execRes,
        cpRes,
        llmRes,
        overviewRes,
        taskAnaRes,
        agentAnaRes,
      ] = await Promise.all([
        listAgents(),
        listTasks({ limit: 100 }),
        listDocuments({ limit: 100 }),
        listMemories({ limit: 100 }),
        listExecutions({ limit: 50 }),
        listAllCheckpoints(),
        fetchLlmProviders().catch(() => null),
        fetchAnalyticsOverview(),
        fetchTaskAnalytics(),
        fetchAgentAnalytics(),
      ]);

      setAgents(agentsRes.items);
      setTasks(tasksRes.items);
      setDocuments(docsRes.items);
      setMemories(memRes.items);
      setExecutions(execRes.items);
      setCheckpoints(cpRes.items);
      if (llmRes) setLlmStatus(llmRes);
      setAnalyticsOverview(overviewRes);
      setTaskAnalytics(taskAnaRes);
      setAgentAnalytics(agentAnaRes);

      if (execRes.items.length > 0) {
        const [logsRes, msgsRes] = await Promise.all([
          listExecutionLogs(execRes.items[0].id),
          listExecutionMessages(execRes.items[0].id),
        ]);
        setExecutionLogs(logsRes.items);
        setExecutionMessages(msgsRes.items);
      } else {
        setExecutionLogs([]);
        setExecutionMessages([]);
      }
    } catch (error: unknown) {
      const message =
        error instanceof Error
          ? error.message
          : "Failed to load platform data from backend";
      setDataError(message);
    } finally {
      setDataLoading(false);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      resetAuthenticatedState();
    });
  }, [resetAuthenticatedState]);

  useEffect(() => {
    const { accessToken, refreshToken } = getStoredTokens();
    if (!accessToken && !refreshToken) {
      setAuthStatus("unauthenticated");
      return;
    }

    fetchCurrentUser()
      .then((profile) => {
        setUser(profile);
        setAuthStatus("authenticated");
        void refreshAllData();
      })
      .catch(() => {
        resetAuthenticatedState();
      });
  }, [refreshAllData, resetAuthenticatedState]);

  useEffect(() => {
    const controller = new AbortController();
    void checkHealth(controller.signal);

    const intervalMs = Math.max(10, preferences.health_poll_seconds) * 1000;
    const timer = window.setInterval(() => {
      void checkHealth();
    }, intervalMs);

    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [checkHealth, preferences.health_poll_seconds]);

  const login = useCallback(
    async (payload: LoginPayload) => {
      const session = await loginUser(payload);
      setUser(session.user);
      setAuthStatus("authenticated");
      await refreshAllData();
    },
    [refreshAllData]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const session = await registerUser(payload);
      setUser(session.user);
      setAuthStatus("authenticated");
      await refreshAllData();
    },
    [refreshAllData]
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } finally {
      resetAuthenticatedState();
    }
  }, [resetAuthenticatedState]);

  const updateProfile = useCallback(
    async (payload: UpdateUserProfilePayload) => {
      const updated = await updateUserProfile(payload);
      setUser(updated);
      return updated;
    },
    []
  );

  const deleteAccount = useCallback(async () => {
    await deleteUserAccount();
    resetAuthenticatedState();
  }, [resetAuthenticatedState]);

  const saveAgentConfig = useCallback(
    async (agentId: string, payload: UpdateAgentConfigurationPayload) => {
      const updated = await updateAgentConfiguration(agentId, payload);
      setAgents((prev) =>
        prev.map((item) => (item.id === agentId ? updated : item))
      );
      return updated;
    },
    []
  );

  const toggleAgentStatus = useCallback(
    async (agentId: string, enabled: boolean, status?: AgentStatus) => {
      const updated = await updateAgentStatus(agentId, enabled, status);
      setAgents((prev) =>
        prev.map((item) => (item.id === agentId ? updated : item))
      );
      const [overviewRes, agentAnaRes] = await Promise.all([
        fetchAnalyticsOverview(),
        fetchAgentAnalytics(),
      ]);
      setAnalyticsOverview(overviewRes);
      setAgentAnalytics(agentAnaRes);
      return updated;
    },
    []
  );

  const submitTask = useCallback(
    async (payload: CreateTaskPayload) => {
      const created = await createTask(payload);
      setTasks((prev) => [created, ...prev]);
      await refreshAnalyticsAndExecutions();
      return created;
    },
    [refreshAnalyticsAndExecutions]
  );

  const editTask = useCallback(
    async (taskId: string, payload: UpdateTaskPayload) => {
      const updated = await updateTask(taskId, payload);
      setTasks((prev) =>
        prev.map((item) => (item.id === taskId ? updated : item))
      );
      await refreshAnalyticsAndExecutions();
      return updated;
    },
    [refreshAnalyticsAndExecutions]
  );

  const removeTask = useCallback(
    async (taskId: string) => {
      await deleteTask(taskId);
      setTasks((prev) => prev.filter((item) => item.id !== taskId));
      await refreshAnalyticsAndExecutions();
    },
    [refreshAnalyticsAndExecutions]
  );

  const createDocumentMeta = useCallback(
    async (payload: CreateDocumentPayload) => {
      const created = await createDocument(payload);
      setDocuments((prev) => [created, ...prev]);
      const overviewRes = await fetchAnalyticsOverview();
      setAnalyticsOverview(overviewRes);
      return created;
    },
    []
  );

  const removeDocument = useCallback(async (documentId: string) => {
    await deleteDocument(documentId);
    setDocuments((prev) => prev.filter((item) => item.id !== documentId));
    const overviewRes = await fetchAnalyticsOverview();
    setAnalyticsOverview(overviewRes);
  }, []);

  const addMemory = useCallback(async (payload: CreateMemoryPayload) => {
    const created = await createMemory(payload);
    setMemories((prev) => [created, ...prev]);
    const overviewRes = await fetchAnalyticsOverview();
    setAnalyticsOverview(overviewRes);
    return created;
  }, []);

  const editMemory = useCallback(
    async (memoryId: string, payload: UpdateMemoryPayload) => {
      const updated = await updateMemory(memoryId, payload);
      setMemories((prev) =>
        prev.map((item) => (item.id === memoryId ? updated : item))
      );
      return updated;
    },
    []
  );

  const removeMemory = useCallback(async (memoryId: string) => {
    await deleteMemory(memoryId);
    setMemories((prev) => prev.filter((item) => item.id !== memoryId));
    const overviewRes = await fetchAnalyticsOverview();
    setAnalyticsOverview(overviewRes);
  }, []);

  const loadLogsForExecution = useCallback(async (executionId: string) => {
    const [logsRes, msgsRes] = await Promise.all([
      listExecutionLogs(executionId),
      listExecutionMessages(executionId),
    ]);
    setExecutionLogs(logsRes.items);
    setExecutionMessages(msgsRes.items);
  }, []);

  const executeTaskById = useCallback(
    async (taskId: string, payload?: ExecuteTaskPayload) => {
      const execution = await executeTask(taskId, payload);
      await Promise.all([
        listTasks({ limit: 100 }).then((r) => setTasks(r.items)),
        listAgents().then((r) => setAgents(r.items)),
        refreshAnalyticsAndExecutions(),
      ]);
      return execution;
    },
    [refreshAnalyticsAndExecutions]
  );

  const cancelExecutionById = useCallback(
    async (executionId: string) => {
      const execution = await cancelExecution(executionId);
      await Promise.all([
        listTasks({ limit: 100 }).then((r) => setTasks(r.items)),
        listAgents().then((r) => setAgents(r.items)),
        refreshAnalyticsAndExecutions(),
      ]);
      return execution;
    },
    [refreshAnalyticsAndExecutions]
  );

  const retryExecutionById = useCallback(
    async (executionId: string) => {
      const execution = await retryExecution(executionId);
      await Promise.all([
        listTasks({ limit: 100 }).then((r) => setTasks(r.items)),
        listAgents().then((r) => setAgents(r.items)),
        refreshAnalyticsAndExecutions(),
      ]);
      return execution;
    },
    [refreshAnalyticsAndExecutions]
  );

  const decideCheckpointById = useCallback(
    async (
      executionId: string,
      checkpointId: string,
      decision: "approve" | "reject",
      note?: string
    ) => {
      const cp = await decideCheckpoint(executionId, checkpointId, decision, note);
      await Promise.all([
        listTasks({ limit: 100 }).then((r) => setTasks(r.items)),
        listAgents().then((r) => setAgents(r.items)),
        refreshAnalyticsAndExecutions(),
      ]);
      return cp;
    },
    [refreshAnalyticsAndExecutions]
  );

  // Live refresh while any execution is running or awaiting approval
  useEffect(() => {
    if (authStatus !== "authenticated") return;
    const hasActive = executions.some(
      (e) => e.status === "running" || e.status === "awaiting_approval"
    );
    if (!hasActive) return;
    const timer = window.setInterval(() => {
      void Promise.all([
        listTasks({ limit: 100 }).then((r) => setTasks(r.items)),
        listAgents().then((r) => setAgents(r.items)),
        listMemories({ limit: 100 }).then((r) => setMemories(r.items)),
        refreshAnalyticsAndExecutions(),
      ]);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [authStatus, executions, refreshAnalyticsAndExecutions]);

  const value = useMemo<PlatformContextValue>(
    () => ({
      healthState,
      refreshHealth,
      authStatus,
      user,
      preferences,
      login,
      register,
      logout,
      updateProfile,
      deleteAccount,
      dataLoading,
      dataError,
      refreshAllData,
      agents,
      saveAgentConfig,
      toggleAgentStatus,
      tasks,
      submitTask,
      editTask,
      removeTask,
      documents,
      createDocumentMeta,
      removeDocument,
      memories,
      addMemory,
      editMemory,
      removeMemory,
      executions,
      executionLogs,
      executionMessages,
      checkpoints,
      llmStatus,
      refreshLlmStatus,
      executeTaskById,
      cancelExecutionById,
      retryExecutionById,
      decideCheckpointById,
      loadLogsForExecution,
      analyticsOverview,
      taskAnalytics,
      agentAnalytics,
    }),
    [
      healthState,
      refreshHealth,
      authStatus,
      user,
      preferences,
      login,
      register,
      logout,
      updateProfile,
      deleteAccount,
      dataLoading,
      dataError,
      refreshAllData,
      agents,
      saveAgentConfig,
      toggleAgentStatus,
      tasks,
      submitTask,
      editTask,
      removeTask,
      documents,
      createDocumentMeta,
      removeDocument,
      memories,
      addMemory,
      editMemory,
      removeMemory,
      executions,
      executionLogs,
      executionMessages,
      checkpoints,
      llmStatus,
      refreshLlmStatus,
      executeTaskById,
      cancelExecutionById,
      retryExecutionById,
      decideCheckpointById,
      loadLogsForExecution,
      analyticsOverview,
      taskAnalytics,
      agentAnalytics,
    ]
  );

  return (
    <PlatformContext.Provider value={value}>
      {children}
    </PlatformContext.Provider>
  );
}

export function usePlatform(): PlatformContextValue {
  const context = useContext(PlatformContext);
  if (!context) {
    throw new Error("usePlatform must be used within a PlatformProvider");
  }
  return context;
}
