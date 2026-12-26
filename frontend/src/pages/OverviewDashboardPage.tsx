import { Link } from "react-router-dom";
import {
  Activity,
  AlertOctagon,
  ArrowRight,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  Server,
  Zap,
} from "lucide-react";
import { AgentPerformanceChart } from "../components/charts/AgentPerformanceChart";
import { ExecutionTrendChart } from "../components/charts/ExecutionTrendChart";
import { PanelCard } from "../components/ui/Card";
import { StatCard } from "../components/ui/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";

export function OverviewDashboardPage() {
  const {
    healthState,
    refreshHealth,
    dataLoading,
    dataError,
    refreshAllData,
    analyticsOverview,
    taskAnalytics,
    agentAnalytics,
    tasks,
    executions,
  } = usePlatform();

  return (
    <div className="space-y-6">
      {dataError && (
        <ErrorState
          title="Unable to Load Workspace Telemetry"
          message={dataError}
          onRetry={() => void refreshAllData()}
        />
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Agents"
          value={analyticsOverview?.total_agents ?? 0}
          hint={`${analyticsOverview?.enabled_agents ?? 0} enabled in PostgreSQL`}
          icon={Bot}
          tone="blue"
        />
        <StatCard
          label="Active Tasks"
          value={analyticsOverview?.active_tasks ?? 0}
          hint="Queued, draft, or running"
          icon={Zap}
          tone="cyan"
        />
        <StatCard
          label="Completed Tasks"
          value={analyticsOverview?.completed_tasks ?? 0}
          hint="Persisted completed records"
          icon={CheckCircle2}
          tone="emerald"
        />
        <StatCard
          label="Failed Tasks"
          value={analyticsOverview?.failed_tasks ?? 0}
          hint="Flagged in database"
          icon={AlertOctagon}
          tone="rose"
        />
      </div>

      {/* Live System Status + Subsystem Matrix */}
      <PanelCard
        glass
        title="System Status & Kernel Readiness"
        subtitle="Live FastAPI /api/v1/health verification and PostgreSQL persistence state"
        action={
          healthState.kind === "connected" ? (
            <StatusBadge variant="healthy" label="BACKEND ONLINE" pulse />
          ) : healthState.kind === "loading" ? (
            <StatusBadge variant="info" label="CHECKING" />
          ) : (
            <StatusBadge variant="warn" label="BACKEND OFFLINE" />
          )
        }
      >
        {healthState.kind === "loading" && (
          <LoadingState message="Probing FastAPI health endpoint (/api/v1/health)..." />
        )}

        {healthState.kind === "error" && (
          <ErrorState
            title="FastAPI Backend Unreachable"
            message={healthState.message}
            onRetry={refreshHealth}
          />
        )}

        {healthState.kind === "connected" && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-800/90 bg-obsidian-950/70 p-3.5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>FastAPI Gateway</span>
                <Server className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
              </div>
              <p className="mt-1.5 font-mono text-sm font-medium text-white">
                {healthState.data.service}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-emerald-400">
                v{healthState.data.version} · {healthState.data.environment}
              </p>
            </div>

            <div className="rounded-lg border border-slate-800/90 bg-obsidian-950/70 p-3.5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>PostgreSQL Database</span>
                <Database
                  className={`h-3.5 w-3.5 ${
                    healthState.data.database === "connected"
                      ? "text-emerald-400"
                      : "text-amber-400"
                  }`}
                  aria-hidden="true"
                />
              </div>
              <p className="mt-1.5 font-mono text-sm font-medium text-white">
                {healthState.data.database === "connected"
                  ? "Connected"
                  : "Unavailable"}
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                Checked {healthState.checkedAt} UTC
              </p>
            </div>

            <div className="rounded-lg border border-slate-800/90 bg-obsidian-950/70 p-3.5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Knowledge & Memory</span>
                <Activity className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              </div>
              <p className="mt-1.5 font-mono text-sm font-medium text-white">
                {(() => {
                  const docCount = analyticsOverview?.total_documents ?? 0;
                  return `${docCount} ${docCount === 1 ? "Doc" : "Docs"}`;
                })()}{" "}
                · {analyticsOverview?.total_memories ?? 0} Mem
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                User-isolated records
              </p>
            </div>

            <div className="rounded-lg border border-slate-800/90 bg-obsidian-950/70 p-3.5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>AI Execution Engine</span>
                <Cpu className="h-3.5 w-3.5 text-violet-400" aria-hidden="true" />
              </div>
              <p className="mt-1.5 font-mono text-sm font-medium text-slate-200">
                Phase 4+ Pending
              </p>
              <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                Tasks persist only in Phase 3
              </p>
            </div>
          </div>
        )}
      </PanelCard>

      {dataLoading ? (
        <LoadingState message="Synchronizing persisted workspace metrics..." />
      ) : (
        <>
          {/* Charts & Telemetry Row */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <PanelCard
              className="xl:col-span-7"
              title="Task Execution Analytics"
              subtitle="Persisted task distribution by status from PostgreSQL"
            >
              <ExecutionTrendChart
                items={taskAnalytics?.by_status ?? []}
                emptyLabel="No persisted tasks yet. Create a task in AI Workspace to populate analytics."
              />
            </PanelCard>

            <PanelCard
              className="xl:col-span-5"
              title="Agent Performance Overview"
              subtitle="Persisted agent roster allocation & execution counts"
              action={
                <Link
                  to="/agents"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 transition hover:text-cyan-300"
                >
                  Manage Agents
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            >
              {agentAnalytics && agentAnalytics.agents.length > 0 ? (
                <AgentPerformanceChart agents={agentAnalytics.agents} />
              ) : (
                <EmptyState
                  title="No Agents Loaded"
                  description="Agent roster records will appear once loaded from PostgreSQL."
                />
              )}
            </PanelCard>
          </div>

          {/* Recent Activity & Quick Actions */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <PanelCard
              className="lg:col-span-7"
              title="Recent Activity"
              subtitle="Latest persisted tasks and execution history records"
              action={
                <Link
                  to="/monitor"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 transition hover:text-cyan-300"
                >
                  Execution Monitor
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              }
            >
              {tasks.length === 0 && executions.length === 0 ? (
                <EmptyState
                  title="No Activity Yet"
                  description="Persist your first task in AI Workspace or add records in Knowledge Hub / Memory Center."
                />
              ) : (
                <ul className="divide-y divide-slate-800/70">
                  {tasks.slice(0, 5).map((task) => (
                    <li
                      key={task.id}
                      className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm text-slate-200">
                          {task.title}
                        </p>
                        <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                          {task.stage_summary}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <StatusBadge variant={task.priority} />
                        <StatusBadge variant={task.status} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </PanelCard>

            <PanelCard
              className="lg:col-span-5"
              title="Quick Command Launch"
              subtitle="Navigate directly to core RK-NEURAL OS subsystems"
            >
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-1">
                {[
                  {
                    to: "/workspace",
                    title: "Persist New Task in AI Workspace",
                    desc: "Create and store task objectives in PostgreSQL",
                  },
                  {
                    to: "/agents",
                    title: "Configure Agent Roster",
                    desc: "Persist model slots, token limits, and tool permissions",
                  },
                  {
                    to: "/knowledge",
                    title: "Open Knowledge Hub",
                    desc: "Manage persisted document metadata records",
                  },
                  {
                    to: "/memory",
                    title: "Manage Memory Center",
                    desc: "Create, pin, and update short/long-term memories",
                  },
                ].map((action) => (
                  <Link
                    key={action.to}
                    to={action.to}
                    className="group flex items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/70 px-3.5 py-2.5 transition hover:border-blue-500/40 hover:bg-slate-900/70"
                  >
                    <div className="min-w-0 pr-3">
                      <p className="truncate text-xs font-semibold text-slate-100 group-hover:text-cyan-300">
                        {action.title}
                      </p>
                      <p className="mt-0.5 truncate text-[11px] text-slate-400">
                        {action.desc}
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-cyan-300" />
                  </Link>
                ))}
              </div>
            </PanelCard>
          </div>
        </>
      )}
    </div>
  );
}
