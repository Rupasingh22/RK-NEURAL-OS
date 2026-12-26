import { useState, type FormEvent } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  Layers,
  Loader2,
  Send,
  Sparkles,
  Terminal,
  Trash2,
} from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { EmptyState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { AIChatPanel } from "../components/workspace/AIChatPanel";
import { usePlatform } from "../context/PlatformContext";
import type { TaskPriority, TaskRecord } from "../types/platform";

const PROMPT_TEMPLATES = [
  {
    label: "Architecture Review",
    title: "Evaluate Multi-Agent Checkpoint Persistence Design",
    description:
      "Assess PostgreSQL state serialization overhead and checkpoint recovery boundaries for concurrent orchestration runs.",
    priority: "high" as TaskPriority,
  },
  {
    label: "Corpus Research",
    title: "Synthesize Semantic Memory Retention Policies",
    description:
      "Compare short-term session TTL strategies against long-term persistent retrieval thresholds.",
    priority: "normal" as TaskPriority,
  },
];

export function AIWorkspacePage() {
  const { agents, tasks, submitTask, removeTask, preferences, dataLoading } =
    usePlatform();
  const [workspaceMode, setWorkspaceMode] = useState<"chat" | "tasks">("chat");

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<TaskPriority>(
    preferences.default_priority
  );
  const [assignedAgentId, setAssignedAgentId] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string>("");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const selectedTask: TaskRecord | undefined =
    tasks.find((t) => t.id === selectedTaskId) ?? tasks[0];

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    setSuccessMsg(null);

    if (title.trim().length < 2 || description.trim().length < 4) {
      setFormError(
        "Task title (min 2 chars) and description (min 4 chars) are required."
      );
      return;
    }

    setSubmitting(true);
    try {
      const created = await submitTask({
        title: title.trim(),
        description: description.trim(),
        priority,
        assigned_agent_id: assignedAgentId || agents[0]?.id || null,
        status: "queued",
      });
      setSelectedTaskId(created.id);
      setTitle("");
      setDescription("");
      setSuccessMsg(`Task "${created.title}" persisted to PostgreSQL.`);
      window.setTimeout(() => setSuccessMsg(null), 3000);
    } catch (err: unknown) {
      setFormError(
        err instanceof Error ? err.message : "Failed to persist task."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const applyTemplate = (template: (typeof PROMPT_TEMPLATES)[number]) => {
    setTitle(template.title);
    setDescription(template.description);
    setPriority(template.priority);
    setFormError(null);
  };

  const handleCopySpec = (task: TaskRecord) => {
    const payload = JSON.stringify(task, null, 2);
    void navigator.clipboard?.writeText(payload);
    setCopiedId(task.id);
    window.setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-800 bg-obsidian-900 p-1">
          <button
            type="button"
            onClick={() => setWorkspaceMode("chat")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition ${
              workspaceMode === "chat"
                ? "bg-blue-500/20 text-cyan-200"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            AI Assistant Studio
          </button>
          <button
            type="button"
            onClick={() => setWorkspaceMode("tasks")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition ${
              workspaceMode === "tasks"
                ? "bg-blue-500/20 text-cyan-200"
                : "text-slate-400 hover:text-white"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Task Persistence Queue ({tasks.length})
          </button>
        </div>
      </div>

      {workspaceMode === "chat" ? (
        <AIChatPanel />
      ) : (
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Left: Task Input & Submission Interface */}
        <PanelCard
          glass
          className="xl:col-span-7"
          title="Task Specification & Persistence"
          subtitle="Persist task objectives to PostgreSQL (AI execution engine connects in Phase 4+)"
          action={
            <div className="flex flex-wrap items-center gap-1.5">
              {PROMPT_TEMPLATES.map((tpl) => (
                <button
                  key={tpl.label}
                  type="button"
                  onClick={() => applyTemplate(tpl)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-700/80 bg-obsidian-950 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-blue-500/40 hover:text-cyan-300"
                >
                  <Sparkles className="h-3 w-3 text-violet-400" aria-hidden="true" />
                  {tpl.label}
                </button>
              ))}
            </div>
          }
        >
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="task-title"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Task Objective Title
              </label>
              <input
                id="task-title"
                name="task_title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Audit Multi-Agent Orchestration Bottlenecks"
                className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 outline-none transition focus:border-blue-500/60 focus:ring-1 focus:ring-blue-500/30"
              />
            </div>

            <div>
              <label
                htmlFor="task-description"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Task Description & Constraints
              </label>
              <textarea
                id="task-description"
                name="task_description"
                rows={6}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe objective scope, expected deliverables, verification criteria, and Knowledge Hub references..."
                className="w-full resize-y rounded-lg border border-slate-800 bg-obsidian-950 px-3.5 py-2.5 text-sm leading-relaxed text-white placeholder-slate-500 outline-none transition focus:border-blue-500/60 focus:ring-1 focus:ring-blue-500/30"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <span className="mb-1.5 block text-xs font-medium text-slate-300">
                  Task Priority
                </span>
                <div className="grid grid-cols-4 gap-1.5">
                  {(["low", "normal", "high", "critical"] as TaskPriority[]).map(
                    (level) => (
                      <button
                        key={level}
                        type="button"
                        onClick={() => setPriority(level)}
                        className={`rounded-lg border px-2 py-2 font-mono text-[11px] uppercase transition ${
                          priority === level
                            ? "border-blue-500/60 bg-blue-500/20 text-cyan-200"
                            : "border-slate-800 bg-obsidian-950 text-slate-400 hover:border-slate-700 hover:text-slate-200"
                        }`}
                      >
                        {level}
                      </button>
                    )
                  )}
                </div>
              </div>

              <div>
                <label
                  htmlFor="entry-agent"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Assigned Lead Agent
                </label>
                <select
                  id="entry-agent"
                  name="assigned_agent_id"
                  value={assignedAgentId || agents[0]?.id || ""}
                  onChange={(e) => setAssignedAgentId(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-100 outline-none transition focus:border-blue-500/60"
                >
                  {agents.map((agent) => (
                    <option key={agent.id} value={agent.id}>
                      {agent.name} ({agent.codename})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {formError && (
              <div
                role="alert"
                className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200"
              >
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                {formError}
              </div>
            )}

            {successMsg && (
              <div
                role="status"
                className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-950/30 px-3 py-2 text-xs text-emerald-200"
              >
                <Check className="h-4 w-4 shrink-0 text-emerald-400" />
                {successMsg}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-4">
              <p className="font-mono text-[11px] text-slate-400">
                Persists task record to PostgreSQL · No AI execution performed
              </p>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-lg border border-blue-500/40 bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2 text-xs font-semibold text-white shadow-glow transition hover:brightness-110 disabled:opacity-60"
              >
                {submitting ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                Submit Task to Queue
              </button>
            </div>
          </form>
        </PanelCard>

        {/* Right: Persisted Queue + Execution Status & Results Shell */}
        <div className="space-y-6 xl:col-span-5">
          <PanelCard
            title="Execution Status & Output Inspector"
            subtitle="Persisted task metadata and Phase 4 execution readiness"
            action={
              selectedTask && <StatusBadge variant={selectedTask.status} />
            }
          >
            {dataLoading ? (
              <LoadingState message="Loading persisted tasks..." />
            ) : !selectedTask ? (
              <EmptyState
                title="No Tasks Persisted"
                description="Submit a task using the workspace form to persist it in PostgreSQL."
              />
            ) : (
              <div className="space-y-4">
                <div className="rounded-lg border border-slate-800 bg-obsidian-950/80 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-[11px] text-cyan-400">
                      {selectedTask.id}
                    </span>
                    <div className="flex items-center gap-2">
                      <StatusBadge variant={selectedTask.priority} />
                      <button
                        type="button"
                        onClick={() => void removeTask(selectedTask.id)}
                        aria-label={`Delete task ${selectedTask.title}`}
                        className="rounded border border-slate-800 p-1 text-slate-400 hover:border-rose-500/40 hover:text-rose-300"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                  <h3 className="mt-1.5 text-sm font-semibold text-white">
                    {selectedTask.title}
                  </h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    {selectedTask.description}
                  </p>
                </div>

                <div className="space-y-2 rounded-lg border border-slate-800 bg-obsidian-950/60 p-3.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 font-medium text-slate-300">
                      <Layers className="h-3.5 w-3.5 text-blue-400" />
                      Execution Pipeline Status
                    </span>
                    <span className="font-mono text-slate-300">
                      {selectedTask.progress}%
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                    {selectedTask.progress > 0 && (
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-blue-500 to-cyan-400 transition-all duration-300"
                        style={{ width: `${selectedTask.progress}%` }}
                      />
                    )}
                  </div>
                  <p className="font-mono text-[11px] text-slate-400">
                    {selectedTask.stage_summary}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-800 bg-obsidian-950/90 p-3.5">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                      <Terminal className="h-3.5 w-3.5 text-violet-400" />
                      Results Presentation Area
                    </span>
                    <button
                      type="button"
                      onClick={() => handleCopySpec(selectedTask)}
                      className="inline-flex items-center gap-1 rounded border border-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300 hover:border-slate-700 hover:text-white"
                    >
                      {copiedId === selectedTask.id ? (
                        <>
                          <Check className="h-3 w-3 text-emerald-400" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" />
                          Copy JSON
                        </>
                      )}
                    </button>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-300">
                    Task is durably stored in PostgreSQL. Autonomous AI agent
                    execution and result synthesis will connect in Phase 4+.
                  </p>
                </div>
              </div>
            )}
          </PanelCard>

          <PanelCard
            title="Persisted Task Queue"
            subtitle={`${tasks.length} task${tasks.length === 1 ? "" : "s"} stored in PostgreSQL`}
          >
            {tasks.length === 0 ? (
              <EmptyState
                title="Queue Empty"
                description="Submitted tasks will appear here and persist across restarts."
              />
            ) : (
              <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                {tasks.map((task) => {
                  const isSelected = selectedTask?.id === task.id;
                  return (
                    <button
                      key={task.id}
                      type="button"
                      onClick={() => setSelectedTaskId(task.id)}
                      className={`w-full rounded-lg border px-3 py-2.5 text-left transition ${
                        isSelected
                          ? "border-blue-500/50 bg-blue-500/10"
                          : "border-slate-800/80 bg-obsidian-950/60 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-mono text-[10px] text-cyan-400">
                          {task.id.slice(0, 8)}
                        </span>
                        <StatusBadge variant={task.status} />
                      </div>
                      <p className="mt-1 truncate text-xs font-medium text-slate-100">
                        {task.title}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}
          </PanelCard>
        </div>
      </div>
      )}
    </div>
  );
}
