import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  Clock,
  Play,
  Plus,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { PanelCard } from "../ui/Card";
import { EmptyState } from "../ui/StateViews";
import { StatusBadge } from "../ui/StatusBadge";
import {
  cancelExecutionStep,
  createExecutionStep,
  decideExecutionStep,
  listExecutionSteps,
  listTools,
  rollbackExecutionStep,
  runExecutionStep,
  type ExecutionStepRecord,
  type ToolDescriptor,
} from "../../services/tools";

export function ControlledToolsPanel({
  executionId,
}: {
  executionId: string;
}) {
  const [tools, setTools] = useState<ToolDescriptor[]>([]);
  const [steps, setSteps] = useState<ExecutionStepRecord[]>([]);
  const [selectedTool, setSelectedTool] = useState("safe_compute");
  const [payloadText, setPayloadText] = useState(
    JSON.stringify({ expression: "(42 * 3) + sqrt(16)" }, null, 2)
  );
  const [decisionNotes, setDecisionNotes] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSteps = useCallback(async () => {
    if (!executionId) {
      setSteps([]);
      return;
    }
    try {
      const data = await listExecutionSteps(executionId);
      setSteps(data);
    } catch {
      // non-fatal
    }
  }, [executionId]);

  useEffect(() => {
    void listTools()
      .then((data) => {
        setTools(data);
        if (data.length > 0 && !data.some((t) => t.name === selectedTool)) {
          setSelectedTool(data[0].name);
          setPayloadText(JSON.stringify(data[0].example_input, null, 2));
        }
      })
      .catch(() => {});
  }, [selectedTool]);

  useEffect(() => {
    void loadSteps();
  }, [loadSteps]);

  const activeTool = tools.find((t) => t.name === selectedTool);
  const completedCount = steps.filter((s) => s.status === "completed").length;
  const awaitingCount = steps.filter((s) => s.status === "awaiting_approval").length;
  const failedCount = steps.filter((s) => s.status === "failed").length;
  const progressPct =
    steps.length > 0 ? Math.round((completedCount / steps.length) * 100) : 0;

  const handlePropose = async () => {
    if (!executionId) return;
    setError(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(payloadText) as Record<string, unknown>;
    } catch {
      setError("Input payload must be valid JSON.");
      return;
    }
    setBusyId("propose");
    try {
      await createExecutionStep(executionId, {
        tool_name: selectedTool,
        input_payload: parsed,
      });
      await loadSteps();
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to propose execution step."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleAction = async (
    stepId: string,
    fn: () => Promise<ExecutionStepRecord>
  ) => {
    setError(null);
    setBusyId(stepId);
    try {
      await fn();
      await loadSteps();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Step action failed.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <PanelCard
      glass
      title="Controlled Autonomous Execution (Phase 7 · EXEC-08)"
      subtitle="Allowlisted, sandboxed tool steps with SHA-256 approval binding and reversible rollbacks"
      action={<StatusBadge variant="healthy" label="NO SHELL ACCESS" />}
    >
      {!executionId ? (
        <EmptyState
          title="Select an Execution"
          description="Select an execution record above to propose, approve, run, or rollback controlled tool steps."
        />
      ) : (
        <div className="space-y-4">
          {error && (
            <div
              role="alert"
              className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200"
            >
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              <span>{error}</span>
            </div>
          )}

          {/* Propose new controlled step */}
          <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-obsidian-950/80 p-3.5 lg:grid-cols-12">
            <div className="space-y-2 lg:col-span-5">
              <label
                htmlFor="p7-tool-select"
                className="block text-[11px] font-medium text-slate-300"
              >
                Allowlisted Tool
              </label>
              <select
                id="p7-tool-select"
                value={selectedTool}
                onChange={(e) => {
                  const name = e.target.value;
                  setSelectedTool(name);
                  const found = tools.find((t) => t.name === name);
                  if (found) {
                    setPayloadText(JSON.stringify(found.example_input, null, 2));
                  }
                }}
                className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-2 font-mono text-xs text-cyan-200 outline-none focus:border-blue-500/60"
              >
                {tools.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.name} [{t.risk_level.toUpperCase()}]
                  </option>
                ))}
              </select>
              {activeTool && (
                <p className="text-[11px] leading-relaxed text-slate-400">
                  {activeTool.description}
                </p>
              )}
            </div>

            <div className="space-y-2 lg:col-span-5">
              <label
                htmlFor="p7-tool-payload"
                className="block text-[11px] font-medium text-slate-300"
              >
                Parameters (JSON)
              </label>
              <textarea
                id="p7-tool-payload"
                rows={3}
                value={payloadText}
                onChange={(e) => setPayloadText(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-2 font-mono text-[11px] text-white outline-none focus:border-blue-500/60"
              />
            </div>

            <div className="flex items-end lg:col-span-2">
              <button
                type="button"
                disabled={busyId === "propose"}
                onClick={() => void handlePropose()}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                Propose
              </button>
            </div>
          </div>

          {/* Step progress summary */}
          {steps.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-obsidian-950/70 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <span className="font-mono text-slate-300">
                  Step Progress: {completedCount}/{steps.length} completed ({progressPct}%)
                </span>
                <div className="flex flex-wrap items-center gap-3 font-mono text-[10px]">
                  {awaitingCount > 0 && (
                    <span className="text-amber-300">
                      {awaitingCount} awaiting approval
                    </span>
                  )}
                  {failedCount > 0 && (
                    <span className="text-rose-300">{failedCount} failed</span>
                  )}
                </div>
              </div>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 via-cyan-400 to-emerald-400 transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>
          )}

          {/* Step timeline */}
          {steps.length === 0 ? (
            <EmptyState
              title="No Execution Steps Yet"
              description="Propose a safe allowlisted tool step above to inspect its risk level, SHA-256 hash, and result."
            />
          ) : (
            <div className="space-y-2.5">
              {steps.map((step) => (
                <div
                  key={step.id}
                  className="rounded-xl border border-slate-800 bg-obsidian-950/75 p-3.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-cyan-300">
                        #{step.step_order} {step.tool_name}
                      </span>
                      <StatusBadge
                        variant={
                          step.risk_level === "high"
                            ? "failed"
                            : step.risk_level === "medium"
                              ? "warn"
                              : "info"
                        }
                        label={`${step.risk_level.toUpperCase()} RISK`}
                      />
                      <StatusBadge
                        variant={
                          step.status === "completed"
                            ? "completed"
                            : step.status === "failed" ||
                                step.status === "rejected" ||
                                step.status === "cancelled" ||
                                step.status === "expired"
                              ? "failed"
                              : step.status === "awaiting_approval"
                                ? "warn"
                                : "queued"
                        }
                        label={step.status.toUpperCase()}
                      />
                      <span className="rounded border border-slate-800 bg-obsidian-900 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                        {step.reversible ? "REVERSIBLE" : "NON-REVERSIBLE"}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 font-mono text-[10px] text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {step.duration_ms !== null ? `${step.duration_ms}ms` : "—"} · {step.attempt_count}/{step.max_attempts}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <ShieldCheck className="h-3 w-3 text-emerald-400" />
                        sha256:{step.action_hash.slice(0, 12)}
                      </span>
                    </div>
                  </div>

                  {/* Proposed parameters preview */}
                  <div className="mt-2">
                    <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-slate-500">
                      Proposed Parameters
                    </p>
                    <pre className="max-h-24 overflow-auto rounded border border-slate-800/80 bg-obsidian-900/70 p-2 font-mono text-[10px] text-cyan-100">
                      {JSON.stringify(step.input_payload, null, 2)}
                    </pre>
                  </div>

                  {step.decision_note && (
                    <p className="mt-2 rounded border border-slate-800 bg-obsidian-900/60 px-2.5 py-1 text-[11px] text-slate-300">
                      Operator note: {step.decision_note}
                    </p>
                  )}

                  {step.error_message && (
                    <p className="mt-2 rounded border border-rose-500/30 bg-rose-950/25 px-2.5 py-1.5 font-mono text-[11px] text-rose-200">
                      {step.error_message}
                    </p>
                  )}

                  {step.output_payload && (
                    <div className="mt-2">
                      <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-slate-500">
                        Result Output
                      </p>
                      <pre className="max-h-28 overflow-auto rounded border border-slate-800 bg-obsidian-900 p-2 font-mono text-[10px] text-slate-200">
                        {JSON.stringify(step.output_payload, null, 2)}
                      </pre>
                    </div>
                  )}

                  {step.status === "awaiting_approval" && (
                    <div className="mt-2.5">
                      <input
                        type="text"
                        aria-label="Approval decision note"
                        placeholder="Optional approval/rejection note..."
                        value={decisionNotes[step.id] ?? ""}
                        onChange={(e) =>
                          setDecisionNotes((prev) => ({
                            ...prev,
                            [step.id]: e.target.value,
                          }))
                        }
                        className="w-full rounded-lg border border-slate-800 bg-obsidian-900 px-2.5 py-1.5 text-[11px] text-slate-200 outline-none focus:border-blue-500/60"
                      />
                    </div>
                  )}

                  <div className="mt-2.5 flex flex-wrap items-center gap-2">
                    {step.status === "awaiting_approval" && (
                      <>
                        <button
                          type="button"
                          disabled={busyId === step.id}
                          onClick={() =>
                            void handleAction(step.id, () =>
                              decideExecutionStep(
                                executionId,
                                step.id,
                                "approve",
                                step.action_hash,
                                decisionNotes[step.id]
                              )
                            )
                          }
                          className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-600/80 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={busyId === step.id}
                          onClick={() =>
                            void handleAction(step.id, () =>
                              decideExecutionStep(
                                executionId,
                                step.id,
                                "reject",
                                step.action_hash,
                                decisionNotes[step.id]
                              )
                            )
                          }
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-600/80 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-500"
                        >
                          <XCircle className="h-3 w-3" />
                          Reject
                        </button>
                      </>
                    )}
                    {(step.status === "pending" ||
                      step.status === "approved" ||
                      (step.status === "failed" &&
                        step.attempt_count < step.max_attempts)) && (
                      <button
                        type="button"
                        disabled={busyId === step.id}
                        onClick={() =>
                          void handleAction(step.id, () =>
                            runExecutionStep(executionId, step.id)
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-blue-500/40 bg-blue-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-500"
                      >
                        <Play className="h-3 w-3" />
                        Run Step
                      </button>
                    )}
                    {(step.status === "pending" ||
                      step.status === "awaiting_approval" ||
                      step.status === "approved") && (
                      <button
                        type="button"
                        disabled={busyId === step.id}
                        onClick={() =>
                          void handleAction(step.id, () =>
                            cancelExecutionStep(executionId, step.id)
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-obsidian-900 px-2.5 py-1 text-[11px] text-slate-300 hover:border-slate-500 hover:text-white"
                      >
                        <Ban className="h-3 w-3" />
                        Cancel
                      </button>
                    )}
                    {step.status === "completed" && step.reversible && (
                      <button
                        type="button"
                        disabled={busyId === step.id}
                        onClick={() =>
                          void handleAction(step.id, () =>
                            rollbackExecutionStep(executionId, step.id)
                          )
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1 text-[11px] text-amber-200 hover:bg-amber-500/25"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Rollback
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </PanelCard>
  );
}
