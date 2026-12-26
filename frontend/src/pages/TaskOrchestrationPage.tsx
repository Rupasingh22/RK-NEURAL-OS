import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clock,
  GitBranch,
  Loader2,
  MessageSquare,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Square,
  XCircle,
} from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { EmptyState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import {
  cancelExecution,
  decideCheckpoint,
  listAllCheckpoints,
  listExecutionLogs,
  listExecutionMessages,
  listExecutions,
  retryExecution,
} from "../services/executions";
import { executeTask } from "../services/tasks";
import type {
  AgentMessageRecord,
  ApprovalCheckpointRecord,
  ExecutionLogRecord,
  TaskExecutionRecord,
} from "../types/platform";

const PIPELINE_STAGES = [
  {
    id: "stg-coord",
    order: 0,
    name: "Coordinator Routing",
    roleKey: "coordinator",
    description:
      "Selects active specialist agents, enforces hop budgets, and supervises parallel execution.",
  },
  {
    id: "stg-1",
    order: 1,
    name: "Intent & Graph Planning",
    roleKey: "planner",
    description:
      "Decomposes objective into a structured execution DAG and flags sensitive actions for approval.",
  },
  {
    id: "stg-2",
    order: 2,
    name: "Evidence & Retrieval",
    roleKey: "research",
    description:
      "Gathers user-isolated Knowledge Hub documents and long-term Memory Center entries.",
  },
  {
    id: "stg-3",
    order: 3,
    name: "Analytical Synthesis",
    roleKey: "analysis",
    description:
      "Evaluates trade-offs, operational risks, and quantitative recommendations.",
  },
  {
    id: "stg-3b",
    order: 4,
    name: "Specialists (Parallel)",
    roleKey: "coding",
    description:
      "Runs selected REAS-06 (Reasoning), CODE-07 (Coding), and EXEC-08 (Dry-Run Safety) in parallel.",
  },
  {
    id: "stg-4",
    order: 5,
    name: "Artifact Authoring",
    roleKey: "writer",
    description:
      "Synthesizes plan, research, analysis, and specialist outputs into a final deliverable.",
  },
  {
    id: "stg-5",
    order: 6,
    name: "Verification & Memory",
    roleKey: "verification",
    description:
      "Audits quality, triggers revision loops if needed, and commits durable memories via MEM-09.",
  },
];

export function TaskOrchestrationPage() {
  const { agents, tasks, editTask, refreshAllData, dataLoading } = usePlatform();
  const [selectedStageId, setSelectedStageId] = useState<string>("stg-1");
  const [executions, setExecutions] = useState<TaskExecutionRecord[]>([]);
  const [checkpoints, setCheckpoints] = useState<ApprovalCheckpointRecord[]>([]);
  const [selectedExecId, setSelectedExecId] = useState<string>("");
  const [messages, setMessages] = useState<AgentMessageRecord[]>([]);
  const [logs, setLogs] = useState<ExecutionLogRecord[]>([]);
  const [launchingTaskId, setLaunchingTaskId] = useState<string | null>(null);
  const [decidingCpId, setDecidingCpId] = useState<string | null>(null);
  const [cpNote, setCpNote] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadOrchestrationState = useCallback(async () => {
    setRefreshing(true);
    try {
      const [execResp, cpResp] = await Promise.all([
        listExecutions({ limit: 30 }),
        listAllCheckpoints(),
      ]);
      setExecutions(execResp.items);
      setCheckpoints(cpResp.items);
      setSelectedExecId((prev) =>
        execResp.items.some((e) => e.id === prev)
          ? prev
          : execResp.items[0]?.id ?? ""
      );
    } catch (err: unknown) {
      setActionError(
        err instanceof Error
          ? err.message
          : "Failed to load orchestration state."
      );
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadOrchestrationState();
  }, [loadOrchestrationState]);

  useEffect(() => {
    if (!selectedExecId) {
      setMessages([]);
      setLogs([]);
      return;
    }
    let mounted = true;
    async function loadDetail() {
      try {
        const [msgResp, logResp] = await Promise.all([
          listExecutionMessages(selectedExecId),
          listExecutionLogs(selectedExecId),
        ]);
        if (!mounted) return;
        setMessages(msgResp.items);
        setLogs(logResp.items);
      } catch {
        // non-fatal
      }
    }
    void loadDetail();
    return () => {
      mounted = false;
    };
  }, [selectedExecId]);

  const activeExec = executions.find((e) => e.id === selectedExecId) ?? null;
  const hasRunning = executions.some(
    (e) => e.status === "running" || e.status === "awaiting_approval"
  );

  // Poll gently while an execution is active
  useEffect(() => {
    if (!hasRunning) return;
    const timer = window.setInterval(() => {
      void loadOrchestrationState();
      if (selectedExecId) {
        void Promise.all([
          listExecutionMessages(selectedExecId),
          listExecutionLogs(selectedExecId),
        ]).then(([m, l]) => {
          setMessages(m.items);
          setLogs(l.items);
        });
      }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [hasRunning, loadOrchestrationState, selectedExecId]);

  const pendingCheckpoints = useMemo(
    () => checkpoints.filter((c) => c.status === "pending"),
    [checkpoints]
  );

  const selectedStage =
    PIPELINE_STAGES.find((stage) => stage.id === selectedStageId) ??
    PIPELINE_STAGES[0];

  const handleRunTask = async (taskId: string) => {
    setActionError(null);
    setLaunchingTaskId(taskId);
    try {
      const exec = await executeTask(taskId, {
        require_verification_gate: false,
      });
      setSelectedExecId(exec.id);
      await Promise.all([loadOrchestrationState(), refreshAllData()]);
    } catch (err: unknown) {
      setActionError(
        err instanceof Error
          ? err.message
          : "Failed to start multi-agent execution."
      );
    } finally {
      setLaunchingTaskId(null);
    }
  };

  const handleDecide = async (
    cp: ApprovalCheckpointRecord,
    decision: "approve" | "reject"
  ) => {
    setActionError(null);
    setDecidingCpId(cp.id);
    try {
      await decideCheckpoint(cp.execution_id, cp.id, decision, cpNote);
      setCpNote("");
      await Promise.all([loadOrchestrationState(), refreshAllData()]);
    } catch (err: unknown) {
      setActionError(
        err instanceof Error ? err.message : "Failed to submit decision."
      );
    } finally {
      setDecidingCpId(null);
    }
  };

  const handleCancel = async (execId: string) => {
    setActionError(null);
    try {
      await cancelExecution(execId);
      await loadOrchestrationState();
    } catch (err: unknown) {
      setActionError(
        err instanceof Error ? err.message : "Failed to cancel execution."
      );
    }
  };

  const handleRetry = async (execId: string) => {
    setActionError(null);
    try {
      const exec = await retryExecution(execId);
      setSelectedExecId(exec.id);
      await loadOrchestrationState();
    } catch (err: unknown) {
      setActionError(
        err instanceof Error ? err.message : "Failed to retry execution."
      );
    }
  };

  if (dataLoading) {
    return (
      <LoadingState message="Loading orchestration topology and persisted tasks..." />
    );
  }

  return (
    <div className="space-y-6">
      {actionError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-rose-500/35 bg-rose-950/30 px-4 py-3 text-xs text-rose-200"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Pending Human Approval Checkpoints */}
      {pendingCheckpoints.length > 0 && (
        <PanelCard
          glass
          title="Human Approval Checkpoints Required"
          subtitle="High-risk or policy-gated steps paused awaiting your explicit decision"
          action={
            <StatusBadge
              variant="high"
              label={`${pendingCheckpoints.length} PENDING`}
            />
          }
        >
          <div className="space-y-3">
            {pendingCheckpoints.map((cp) => (
              <div
                key={cp.id}
                className="rounded-xl border border-amber-500/35 bg-amber-950/20 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <ShieldAlert className="h-4 w-4 text-amber-400" />
                      <h3 className="text-xs font-semibold text-white">
                        {cp.title}
                      </h3>
                    </div>
                    <p className="text-xs text-amber-100/80">{cp.summary}</p>
                    <p className="font-mono text-[10px] text-slate-400">
                      {cp.checkpoint_key} · {cp.stage_name} · Exec{" "}
                      {cp.execution_id.slice(0, 8)}
                    </p>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={cpNote}
                    onChange={(e) => setCpNote(e.target.value)}
                    placeholder="Optional approval/rejection note..."
                    className="min-w-[220px] flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-1.5 text-xs text-white outline-none focus:border-blue-500/60"
                  />
                  <button
                    type="button"
                    disabled={decidingCpId === cp.id}
                    onClick={() => void handleDecide(cp, "approve")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-600/80 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve & Resume
                  </button>
                  <button
                    type="button"
                    disabled={decidingCpId === cp.id}
                    onClick={() => void handleDecide(cp, "reject")}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-600/80 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </PanelCard>
      )}

      {/* Multi-Agent Execution Graph */}
      <PanelCard
        glass
        title="Multi-Agent Execution Graph (Phase 5 · LangGraph)"
        subtitle="Dynamic routing, parallel specialist stages, revision loops, and human approval checkpoints"
        action={
          <div className="flex items-center gap-2">
            <span className="flex items-center gap-1.5 font-mono text-xs text-cyan-300">
              <GitBranch className="h-3.5 w-3.5" />
              {agents.filter((a) => a.enabled).length} / {agents.length} Agents Active
            </span>
            <button
              type="button"
              onClick={() => void loadOrchestrationState()}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1 text-[11px] text-slate-300 hover:border-blue-500/40"
            >
              <RefreshCw
                className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`}
              />
              Refresh
            </button>
          </div>
        }
      >
        <div className="-mx-2 overflow-x-auto px-2 pb-3 pt-1">
          <div className="flex min-w-[960px] items-stretch gap-2.5">
            {PIPELINE_STAGES.map((stage, index) => {
              const assignedAgent = agents.find(
                (a) => a.role_key === stage.roleKey
              );
              const isSelected = selectedStage.id === stage.id;
              const isCurrentNode =
                activeExec?.status === "running" &&
                activeExec?.current_node === stage.roleKey;
              return (
                <div key={stage.id} className="flex flex-1 items-center gap-2.5">
                  <button
                    type="button"
                    onClick={() => setSelectedStageId(stage.id)}
                    className={`flex h-full w-full flex-col justify-between rounded-xl border p-3 text-left transition ${
                      isCurrentNode
                        ? "border-cyan-400 bg-cyan-500/15 shadow-glow"
                        : isSelected
                          ? "border-blue-500/60 bg-blue-500/10 shadow-glow"
                          : "border-slate-800 bg-obsidian-950/80 hover:border-slate-700"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                          Stage {stage.order}
                        </span>
                        <Clock
                          className={`h-3.5 w-3.5 ${
                            isCurrentNode
                              ? "animate-pulse text-cyan-300"
                              : "text-slate-500"
                          }`}
                        />
                      </div>
                      <h3 className="mt-1.5 min-h-[2rem] text-xs font-semibold leading-4 text-white">
                        {stage.name}
                      </h3>
                      <p className="mt-1 font-mono text-[10px] text-cyan-300">
                        {assignedAgent?.codename ?? stage.roleKey.toUpperCase()}
                      </p>
                    </div>
                    <div className="mt-2 font-mono text-[10px] text-slate-400">
                      {assignedAgent?.status?.toUpperCase() ?? "READY"}
                    </div>
                  </button>
                  {index < PIPELINE_STAGES.length - 1 && (
                    <ArrowRight
                      className="h-3.5 w-3.5 shrink-0 text-slate-600"
                      aria-hidden="true"
                    />
                  )}
                </div>
              );
            })}
          </div>
        </div>
        <p className="mt-2 text-xs text-slate-400">{selectedStage.description}</p>
      </PanelCard>

      {/* Launch Tasks & Execution History */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <PanelCard
          className="lg:col-span-5"
          title="Launch Multi-Agent Task"
          subtitle="Trigger real LangGraph execution on persisted PostgreSQL tasks"
        >
          {tasks.length === 0 ? (
            <EmptyState
              title="No Persisted Tasks"
              description="Submit a task in AI Workspace (Task Persistence Queue tab) to run it through the multi-agent graph."
            />
          ) : (
            <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
              {tasks.map((task) => {
                const isRunning = task.status === "running";
                const canRun = !isRunning;
                return (
                  <div
                    key={task.id}
                    className="rounded-xl border border-slate-800 bg-obsidian-950/75 p-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <span className="font-mono text-[10px] text-cyan-400">
                          {task.id.slice(0, 8)}
                        </span>
                        <p className="truncate text-xs font-semibold text-white">
                          {task.title}
                        </p>
                      </div>
                      <StatusBadge variant={task.status} />
                    </div>
                    <div className="mt-2.5 flex flex-wrap items-center gap-2">
                      <select
                        aria-label={`Assign agent for ${task.title}`}
                        value={task.assigned_agent_id ?? ""}
                        onChange={(e) =>
                          void editTask(task.id, {
                            assigned_agent_id: e.target.value || null,
                          })
                        }
                        className="min-w-0 flex-1 rounded-md border border-slate-800 bg-obsidian-900 px-2 py-1 text-[11px] text-slate-200 outline-none focus:border-blue-500/60"
                      >
                        <option value="">Auto (Coordinator)</option>
                        {agents.map((agent) => (
                          <option key={agent.id} value={agent.id}>
                            {agent.name} ({agent.codename})
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        disabled={!canRun || launchingTaskId === task.id}
                        onClick={() => void handleRunTask(task.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-gradient-to-r from-blue-600 to-violet-600 px-3 py-1 text-[11px] font-semibold text-white hover:brightness-110 disabled:opacity-50"
                      >
                        {launchingTaskId === task.id || isRunning ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Play className="h-3 w-3" />
                        )}
                        {isRunning ? "Running" : "Execute"}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </PanelCard>

        <PanelCard
          className="lg:col-span-7"
          title="Executions & Agent Activity Timeline"
          subtitle="Live handoffs, critiques, specialist findings, and structured logs"
        >
          {executions.length === 0 ? (
            <EmptyState
              title="No Executions Yet"
              description="Click Execute on a persisted task to launch a real multi-agent LangGraph run."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Select execution"
                  value={selectedExecId}
                  onChange={(e) => setSelectedExecId(e.target.value)}
                  className="min-w-0 flex-1 rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-1.5 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                >
                  {executions.map((exec) => (
                    <option key={exec.id} value={exec.id}>
                      {exec.id.slice(0, 8)} · {exec.status.toUpperCase()} ·{" "}
                      {exec.stage_name} ({exec.total_tokens ?? 0} tok)
                    </option>
                  ))}
                </select>
                {activeExec &&
                  (activeExec.status === "running" ||
                    activeExec.status === "awaiting_approval") && (
                    <button
                      type="button"
                      onClick={() => void handleCancel(activeExec.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/15 px-2.5 py-1.5 text-xs text-rose-200 hover:bg-rose-500/25"
                    >
                      <Square className="h-3 w-3" />
                      Cancel
                    </button>
                  )}
                {activeExec &&
                  (activeExec.status === "failed" ||
                    activeExec.status === "cancelled") && (
                    <button
                      type="button"
                      onClick={() => void handleRetry(activeExec.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-blue-500/15 px-2.5 py-1.5 text-xs text-cyan-200 hover:bg-blue-500/25"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Retry
                    </button>
                  )}
              </div>

              {/* Agent-to-Agent Communication Timeline */}
              <div>
                <p className="mb-2 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-slate-400">
                  <MessageSquare className="h-3.5 w-3.5 text-cyan-400" />
                  Agent Communication ({messages.length})
                </p>
                <div className="max-h-56 space-y-2 overflow-y-auto rounded-lg border border-slate-800/80 bg-obsidian-950/70 p-3">
                  {messages.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No agent messages recorded yet.
                    </p>
                  ) : (
                    messages.map((msg) => (
                      <div
                        key={msg.id}
                        className="rounded-lg border border-slate-800 bg-obsidian-900/90 p-2.5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px]">
                          <span className="text-cyan-300">
                            {msg.from_codename} → {msg.to_codename}
                            {msg.correlation_id ? (
                              <span className="ml-2 text-slate-500">
                                #{msg.correlation_id}
                              </span>
                            ) : null}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {msg.delivery_status && (
                              <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[9px] uppercase text-emerald-300">
                                {msg.delivery_status}
                              </span>
                            )}
                            <StatusBadge
                              variant="info"
                              label={msg.message_type.toUpperCase()}
                            />
                          </div>
                        </div>
                        <p className="mt-1 leading-relaxed text-slate-200">
                          {msg.content}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* Recent Structured Logs */}
              <div>
                <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-slate-400">
                  Execution Logs ({logs.length})
                </p>
                <div className="max-h-40 space-y-1 overflow-y-auto rounded-lg border border-slate-800/80 bg-obsidian-950/90 p-2.5 font-mono text-[11px]">
                  {logs.map((log) => (
                    <div key={log.id} className="text-slate-300">
                      <span className="text-slate-500">[{log.component}]</span>{" "}
                      <span
                        className={
                          log.level === "ERROR"
                            ? "text-rose-400"
                            : log.level === "WARN"
                              ? "text-amber-300"
                              : "text-emerald-300"
                        }
                      >
                        {log.level}
                      </span>{" "}
                      {log.message}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </PanelCard>
      </div>
    </div>
  );
}
