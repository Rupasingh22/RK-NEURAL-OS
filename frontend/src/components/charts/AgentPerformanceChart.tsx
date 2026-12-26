import type { AgentAnalyticsItem } from "../../types/platform";

interface AgentPerformanceChartProps {
  agents: AgentAnalyticsItem[];
}

export function AgentPerformanceChart({ agents }: AgentPerformanceChartProps) {
  const maxWorkload = Math.max(
    ...agents.map((a) => Math.max(a.assigned_tasks, a.executions_count)),
    1
  );

  return (
    <div className="space-y-3.5">
      {agents.map((agent) => {
        const totalLoad = agent.assigned_tasks + agent.executions_count;
        const widthPct =
          totalLoad > 0
            ? Math.max(Math.round((totalLoad / (maxWorkload * 2)) * 100), 2)
            : 0;
        return (
          <div key={agent.agent_id} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span className="font-mono text-[11px] text-cyan-400">
                  {agent.codename}
                </span>
                <span className="font-medium text-slate-200">{agent.name}</span>
              </div>
              <div className="flex items-center gap-3 font-mono text-[11px] text-slate-400">
                <span>
                  {agent.assigned_tasks} task{agent.assigned_tasks === 1 ? "" : "s"}
                </span>
                <span className="text-slate-200">
                  {agent.executions_count} exec{agent.executions_count === 1 ? "" : "s"}
                </span>
              </div>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800/90">
              {widthPct > 0 && (
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 via-violet-500 to-cyan-400 transition-all duration-500"
                  style={{ width: `${widthPct}%` }}
                />
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
