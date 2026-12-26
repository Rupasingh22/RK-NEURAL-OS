import { useState } from "react";
import { AlertTriangle, Ban, RotateCcw, Terminal } from "lucide-react";
import { ControlledToolsPanel } from "../components/monitor/ControlledToolsPanel";
import { PanelCard } from "../components/ui/Card";
import { EmptyState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";

export function ExecutionMonitorPage() {
  const {
    tasks,
    executions,
    executionLogs,
    loadLogsForExecution,
    cancelExecutionById,
    retryExecutionById,
    dataLoading,
  } = usePlatform();
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [logFilter, setLogFilter] = useState<"ALL" | "INFO" | "WARN" | "ERROR">(
    "ALL"
  );
  const [selectedExecutionId, setSelectedExecutionId] = useState<string>(
    executions[0]?.id ?? ""
  );
  const [execActionError, setExecActionError] = useState<string | null>(null);
  const [execActionBusy, setExecActionBusy] = useState(false);

  const activeExecutionId = executions.some(
    (item) => item.id === selectedExecutionId
  )
    ? selectedExecutionId
    : (executions[0]?.id ?? "");
  const activeExecution = executions.find((item) => item.id === activeExecutionId);

  const handleCancelExecution = async () => {
    if (!activeExecution) return;
    setExecActionError(null);
    setExecActionBusy(true);
    try {
      await cancelExecutionById(activeExecution.id);
    } catch (err: unknown) {
      setExecActionError(
        err instanceof Error ? err.message : "Failed to cancel execution."
      );
    } finally {
      setExecActionBusy(false);
    }
  };

  const handleRetryExecution = async () => {
    if (!activeExecution) return;
    setExecActionError(null);
    setExecActionBusy(true);
    try {
      await retryExecutionById(activeExecution.id);
    } catch (err: unknown) {
      setExecActionError(
        err instanceof Error ? err.message : "Failed to retry execution."
      );
    } finally {
      setExecActionBusy(false);
    }
  };

  const filteredExecutions = executions.filter(
    (item) => statusFilter === "all" || item.status === statusFilter
  );

  const filteredLogs = executionLogs.filter(
    (entry) => logFilter === "ALL" || entry.level === logFilter
  );

  const errorExecutions = executions.filter(
    (item) => item.status === "failed" || Boolean(item.error_message)
  );

  const handleSelectExecution = (executionId: string) => {
    setSelectedExecutionId(executionId);
    void loadLogsForExecution(executionId);
  };

  if (dataLoading) {
    return (
      <LoadingState message="Loading execution history and logs from PostgreSQL..." />
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <PanelCard
          className="xl:col-span-6"
          title="Execution History"
          subtitle="Persisted execution records linked to tasks (AI runtime connects Phase 4+)"
          action={
            <select
              id="execution-status-filter"
              name="execution_status_filter"
              aria-label="Filter executions by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1 text-xs text-slate-200 outline-none focus:border-blue-500/60"
            >
              <option value="all">All Statuses</option>
              <option value="pending">Pending</option>
              <option value="running">Running</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
            </select>
          }
        >
          {filteredExecutions.length === 0 ? (
            <EmptyState
              title="No Execution Records"
              description="Create a task in AI Workspace to persist an execution record and inspect its logs."
            />
          ) : (
            <div className="space-y-2.5">
              {filteredExecutions.map((exec) => {
                const task = tasks.find((t) => t.id === exec.task_id);
                const isSelected = activeExecutionId === exec.id;
                return (
                  <button
                    key={exec.id}
                    type="button"
                    onClick={() => handleSelectExecution(exec.id)}
                    className={`w-full rounded-xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-blue-500/50 bg-blue-500/10"
                        : "border-slate-800 bg-obsidian-950/75 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs text-cyan-400">
                        {exec.id.slice(0, 8)}
                      </span>
                      <StatusBadge
                        variant={
                          exec.status === "completed"
                            ? "completed"
                            : exec.status === "failed"
                              ? "failed"
                              : exec.status === "running"
                                ? "running"
                                : "queued"
                        }
                        label={exec.status.toUpperCase()}
                      />
                    </div>
                    <p className="mt-1.5 text-sm font-medium text-white">
                      {task?.title ?? `Task ${exec.task_id.slice(0, 8)}`}
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-slate-400">
                      {exec.stage_name}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </PanelCard>

        <PanelCard
          className="xl:col-span-6"
          title="Error Monitoring"
          subtitle="Persisted execution faults reported by backend records"
          action={
            <StatusBadge
              variant={errorExecutions.length > 0 ? "error" : "healthy"}
              label={
                errorExecutions.length > 0
                  ? `${errorExecutions.length} FAULT${errorExecutions.length === 1 ? "" : "S"}`
                  : "0 FAULTS"
              }
            />
          }
        >
          {errorExecutions.length === 0 ? (
            <EmptyState
              title="No Execution Faults"
              description="No failed execution records or runtime errors are currently logged in PostgreSQL."
            />
          ) : (
            <div className="space-y-3">
              {errorExecutions.map((err) => (
                <div
                  key={err.id}
                  className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-4"
                >
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                    <div>
                      <p className="font-mono text-xs font-semibold text-rose-200">
                        {err.id.slice(0, 8)} · {err.stage_name}
                      </p>
                      <p className="mt-1 text-xs text-rose-100">
                        {err.error_message ?? "Execution marked failed"}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </PanelCard>
      </div>

      {/* Selected Execution Controls */}
      {activeExecution && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-obsidian-900/70 px-4 py-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-cyan-300">
              Active: {activeExecution.id.slice(0, 8)}
            </span>
            <StatusBadge
              variant={
                activeExecution.status === "completed"
                  ? "completed"
                  : activeExecution.status === "failed" ||
                      activeExecution.status === "cancelled"
                    ? "failed"
                    : activeExecution.status === "running"
                      ? "running"
                      : "queued"
              }
              label={activeExecution.status.toUpperCase()}
            />
            {execActionError && (
              <span className="text-rose-300">{execActionError}</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {(activeExecution.status === "running" ||
              activeExecution.status === "awaiting_approval" ||
              activeExecution.status === "pending") && (
              <button
                type="button"
                disabled={execActionBusy}
                onClick={() => void handleCancelExecution()}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-600/20 px-2.5 py-1.5 text-[11px] font-medium text-rose-200 hover:bg-rose-600/30 disabled:opacity-50"
              >
                <Ban className="h-3.5 w-3.5" />
                Cancel Execution
              </button>
            )}
            {(activeExecution.status === "failed" ||
              activeExecution.status === "cancelled") && (
              <button
                type="button"
                disabled={execActionBusy}
                onClick={() => void handleRetryExecution()}
                className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-blue-600/20 px-2.5 py-1.5 text-[11px] font-medium text-cyan-200 hover:bg-blue-600/30 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Retry Execution
              </button>
            )}
          </div>
        </div>
      )}

      {/* Controlled Tool Execution (Phase 7) */}
      <ControlledToolsPanel executionId={activeExecutionId} />

      {/* Execution Logs Console */}
      <PanelCard
        glass
        title="Execution Logs Interface"
        subtitle={
          activeExecutionId
            ? `Persisted logs for execution ${activeExecutionId.slice(0, 8)}`
            : "Select an execution record above to inspect persisted logs"
        }
        action={
          <div className="inline-flex rounded-lg border border-slate-800 bg-obsidian-950 p-0.5">
            {(["ALL", "INFO", "WARN", "ERROR"] as const).map((level) => (
              <button
                key={level}
                type="button"
                onClick={() => setLogFilter(level)}
                className={`rounded-md px-2.5 py-1 font-mono text-[11px] transition ${
                  logFilter === level
                    ? "bg-blue-500/20 text-cyan-300"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {level}
              </button>
            ))}
          </div>
        }
      >
        {filteredLogs.length === 0 ? (
          <EmptyState
            title="No Execution Logs Available"
            description="Submit a task in AI Workspace or adjust the log level filter."
          />
        ) : (
          <div className="max-h-80 space-y-1.5 overflow-y-auto rounded-lg border border-slate-800 bg-obsidian-950 p-3 font-mono text-xs">
            {filteredLogs.map((entry) => (
              <div
                key={entry.id}
                className="flex flex-col gap-1 rounded px-2 py-1.5 hover:bg-slate-900/70 sm:flex-row sm:items-baseline sm:gap-3"
              >
                <span className="shrink-0 text-[11px] text-slate-500">
                  {entry.created_at.slice(11, 23)}
                </span>
                <span className="shrink-0">
                  <StatusBadge
                    variant={
                      entry.level === "INFO"
                        ? "info"
                        : entry.level === "WARN"
                          ? "warn"
                          : "error"
                    }
                    label={entry.level}
                  />
                </span>
                <span className="shrink-0 text-[11px] text-violet-300">
                  [{entry.component}]
                </span>
                <span className="flex items-center gap-1.5 text-slate-200">
                  <Terminal className="hidden h-3 w-3 shrink-0 text-slate-500 sm:inline" />
                  {entry.message}
                </span>
              </div>
            ))}
          </div>
        )}
      </PanelCard>
    </div>
  );
}
