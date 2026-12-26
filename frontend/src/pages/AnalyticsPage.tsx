import { useEffect, useState } from "react";
import { BarChart3, CheckCircle2, Cpu, Database } from "lucide-react";
import { AgentPerformanceChart } from "../components/charts/AgentPerformanceChart";
import { CompletionDonutChart } from "../components/charts/CompletionDonutChart";
import { ExecutionTrendChart } from "../components/charts/ExecutionTrendChart";
import { PanelCard } from "../components/ui/Card";
import { StatCard } from "../components/ui/StatCard";
import { EmptyState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import {
  fetchRagStatus,
  listEvalRuns,
  type EvalRunRecord,
  type RagStatus,
} from "../services/rag";
import {
  fetchSystemMetrics,
  type SystemMetricsResponse,
} from "../services/system";

export function AnalyticsPage() {
  const {
    analyticsOverview,
    taskAnalytics,
    agentAnalytics,
    tasks,
    dataLoading,
  } = usePlatform();
  const [ragStatus, setRagStatus] = useState<RagStatus | null>(null);
  const [evalRuns, setEvalRuns] = useState<EvalRunRecord[]>([]);
  const [sysMetrics, setSysMetrics] = useState<SystemMetricsResponse | null>(null);

  useEffect(() => {
    void fetchRagStatus().then(setRagStatus).catch(() => {});
    void listEvalRuns().then(setEvalRuns).catch(() => {});
    void fetchSystemMetrics().then(setSysMetrics).catch(() => {});
  }, []);

  if (dataLoading) {
    return (
      <LoadingState message="Computing persisted analytics from PostgreSQL..." />
    );
  }

  const taskBreakdown = [
    {
      label: "Completed",
      value: tasks.filter((t) => t.status === "completed").length,
      color: "#34d399",
      dotClass: "bg-emerald-400",
    },
    {
      label: "Queued / Running",
      value: tasks.filter(
        (t) => t.status === "queued" || t.status === "running"
      ).length,
      color: "#38bdf8",
      dotClass: "bg-cyan-400",
    },
    {
      label: "Drafts",
      value: tasks.filter((t) => t.status === "draft").length,
      color: "#8b5cf6",
      dotClass: "bg-violet-500",
    },
    {
      label: "Failed",
      value: tasks.filter((t) => t.status === "failed").length,
      color: "#f43f5e",
      dotClass: "bg-rose-500",
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Tasks"
          value={analyticsOverview?.total_tasks ?? 0}
          hint="Persisted in PostgreSQL"
          icon={BarChart3}
          tone="cyan"
        />
        <StatCard
          label="Completed Tasks"
          value={analyticsOverview?.completed_tasks ?? 0}
          hint={`${analyticsOverview?.failed_tasks ?? 0} failed`}
          icon={CheckCircle2}
          tone="emerald"
        />
        <StatCard
          label="Executions Logged"
          value={analyticsOverview?.total_executions ?? 0}
          hint="Execution history rows"
          icon={Database}
          tone="blue"
        />
        <StatCard
          label="Enabled Agents"
          value={analyticsOverview?.enabled_agents ?? 0}
          hint={`of ${analyticsOverview?.total_agents ?? 0} total`}
          icon={Cpu}
          tone="violet"
        />
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <PanelCard
          className="xl:col-span-7"
          glass
          title="Task Analytics by Priority"
          subtitle="Live counts grouped by task priority in PostgreSQL"
        >
          <ExecutionTrendChart
            items={taskAnalytics?.by_priority ?? []}
            emptyLabel="No persisted tasks yet."
          />
        </PanelCard>

        <PanelCard
          className="xl:col-span-5"
          title="Workspace Task Distribution"
          subtitle="Current task breakdown by lifecycle status"
        >
          <CompletionDonutChart
            segments={taskBreakdown}
            centerLabel="Tasks"
            centerValue={tasks.length}
          />
        </PanelCard>
      </div>

      {/* Agent Performance + Statistics Table */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <PanelCard
          className="xl:col-span-5"
          title="Agent Workload Comparison"
          subtitle="Assigned tasks and execution history per agent"
        >
          {agentAnalytics && agentAnalytics.agents.length > 0 ? (
            <AgentPerformanceChart agents={agentAnalytics.agents} />
          ) : (
            <EmptyState
              title="No Agent Data"
              description="Agent metrics will appear once loaded."
            />
          )}
        </PanelCard>

        <PanelCard
          className="xl:col-span-7"
          title="Execution Statistics Breakdown"
          subtitle="Per-agent operational statistics from PostgreSQL"
        >
          {!agentAnalytics || agentAnalytics.agents.length === 0 ? (
            <EmptyState
              title="No Agent Statistics"
              description="No agents found for this operator account."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                    <th className="pb-2.5 pr-4">Agent</th>
                    <th className="pb-2.5 pr-4">Codename</th>
                    <th className="pb-2.5 pr-4">Status</th>
                    <th className="pb-2.5 pr-4 text-right">Assigned Tasks</th>
                    <th className="pb-2.5 text-right">Executions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {agentAnalytics.agents.map((agent) => (
                    <tr key={agent.agent_id} className="hover:bg-slate-900/40">
                      <td className="py-3 pr-4 font-medium text-white">
                        {agent.name}
                      </td>
                      <td className="py-3 pr-4 font-mono text-[11px] text-cyan-400">
                        {agent.codename}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge
                          variant={agent.enabled ? "standby" : "idle"}
                          label={agent.enabled ? "ENABLED" : "DISABLED"}
                        />
                      </td>
                      <td className="py-3 pr-4 text-right font-mono text-slate-300">
                        {agent.assigned_tasks}
                      </td>
                      <td className="py-3 text-right font-mono text-slate-300">
                        {agent.executions_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </PanelCard>
      </div>

      {/* Phase 8 RAG & AI Evaluation Metrics */}
      <PanelCard
        glass
        title="RAG Performance & AI Evaluation History (Phase 8)"
        subtitle={
          ragStatus
            ? `Vector backend: ${ragStatus.vector_backend} · ${ragStatus.indexed_documents}/${ragStatus.total_documents} docs indexed · ${ragStatus.total_chunks} chunks (${ragStatus.embedded_chunks} embedded)`
            : "Loading RAG telemetry..."
        }
        action={
          ragStatus && (
            <StatusBadge
              variant={ragStatus.pgvector_installed ? "healthy" : "warn"}
              label={
                ragStatus.pgvector_installed
                  ? "PGVECTOR ACTIVE"
                  : "JSONB FALLBACK"
              }
            />
          )
        }
      >
        {evalRuns.length === 0 ? (
          <EmptyState
            title="No Evaluation Runs Yet"
            description="Create an evaluation dataset via POST /api/v1/eval/datasets and run it to track precision, recall, groundedness, and latency."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 font-mono text-[11px] uppercase tracking-wider text-slate-400">
                  <th className="pb-2.5 pr-4">Mode</th>
                  <th className="pb-2.5 pr-4 text-right">Cases</th>
                  <th className="pb-2.5 pr-4 text-right">Precision</th>
                  <th className="pb-2.5 pr-4 text-right">Recall</th>
                  <th className="pb-2.5 pr-4 text-right">Relevance</th>
                  <th className="pb-2.5 pr-4 text-right">Faithfulness (est.)</th>
                  <th className="pb-2.5 pr-4 text-right">Citations</th>
                  <th className="pb-2.5 text-right">Avg Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {evalRuns.map((run) => (
                  <tr key={run.id} className="hover:bg-slate-900/40">
                    <td className="py-2.5 pr-4 font-mono text-cyan-300">
                      {run.mode}
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-slate-300">
                      {run.total_cases}
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-emerald-300">
                      {(run.avg_precision * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-emerald-300">
                      {(run.avg_recall * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-slate-200">
                      {(run.avg_relevance * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-violet-300">
                      {(run.avg_faithfulness * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-slate-200">
                      {(run.avg_citation_accuracy * 100).toFixed(0)}%
                    </td>
                    <td className="py-2.5 text-right font-mono text-slate-400">
                      {run.avg_latency_ms.toFixed(1)}ms
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </PanelCard>

      {/* Phase 9 Security & Performance Telemetry */}
      <PanelCard
        glass
        title="Security & Performance Telemetry (Phase 9)"
        subtitle={
          sysMetrics
            ? `Uptime: ${sysMetrics.uptime_seconds}s · DB Pool: ${sysMetrics.database_pool.pool_size}+${sysMetrics.database_pool.max_overflow} · JWT: ${sysMetrics.security_controls.jwt_algorithm}`
            : "Loading operational telemetry..."
        }
        action={
          sysMetrics && (
            <StatusBadge
              variant="healthy"
              label={
                sysMetrics.security_controls.rate_limit_enabled
                  ? "RATE LIMIT + HEADERS ON"
                  : "HEADERS ON"
              }
            />
          )
        }
      >
        {sysMetrics ? (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">Requests</p>
                <p className="mt-1 font-mono text-lg font-semibold text-white">
                  {sysMetrics.total_requests}
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">Avg Latency</p>
                <p className="mt-1 font-mono text-lg font-semibold text-cyan-300">
                  {sysMetrics.latency_ms.avg}ms
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">p95 Latency</p>
                <p className="mt-1 font-mono text-lg font-semibold text-violet-300">
                  {sysMetrics.latency_ms.p95}ms
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">4xx / 5xx</p>
                <p className="mt-1 font-mono text-lg font-semibold text-amber-300">
                  {sysMetrics.error_4xx} / {sysMetrics.error_5xx}
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">Rate Limited</p>
                <p className="mt-1 font-mono text-lg font-semibold text-rose-300">
                  {sysMetrics.rate_limited_count}
                </p>
              </div>
              <div className="rounded-lg border border-slate-800 bg-obsidian-950/75 p-3">
                <p className="font-mono text-[10px] text-slate-400">Injections Flagged</p>
                <p className="mt-1 font-mono text-lg font-semibold text-emerald-300">
                  {sysMetrics.prompt_injections_flagged}
                </p>
              </div>
            </div>

            {sysMetrics.recent_security_events.length > 0 && (
              <div className="max-h-48 overflow-y-auto rounded-lg border border-slate-800 bg-obsidian-950/80 p-3 font-mono text-[11px]">
                <p className="mb-2 text-[10px] uppercase tracking-wider text-slate-400">
                  Recent Security Audit Events
                </p>
                <div className="space-y-1">
                  {sysMetrics.recent_security_events.slice(0, 10).map((ev, i) => (
                    <div key={`${ev.timestamp}-${i}`} className="flex flex-wrap items-center gap-2">
                      <span className="text-slate-500">{ev.timestamp.slice(11, 19)}</span>
                      <StatusBadge
                        variant={ev.severity === "warn" ? "warn" : "info"}
                        label={ev.event_type}
                      />
                      <span className="text-slate-300">{ev.summary}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <EmptyState
            title="Metrics Unavailable"
            description="Authenticate and refresh to view live API latency and security audit events."
          />
        )}
      </PanelCard>
    </div>
  );
}
