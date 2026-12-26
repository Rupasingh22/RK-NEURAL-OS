import type { StatusBreakdownItem } from "../../types/platform";

interface ExecutionTrendChartProps {
  items: StatusBreakdownItem[];
  emptyLabel?: string;
}

export function ExecutionTrendChart({
  items,
  emptyLabel = "No persisted tasks recorded yet.",
}: ExecutionTrendChartProps) {
  if (items.length === 0) {
    return (
      <div className="flex h-44 items-center justify-center rounded-lg border border-dashed border-slate-800 bg-obsidian-950/40 text-xs text-slate-400">
        {emptyLabel}
      </div>
    );
  }

  const maxVal = Math.max(...items.map((item) => item.count), 1);

  return (
    <div className="space-y-3">
      {items.map((item) => {
        const pct =
          item.count > 0 ? Math.max(Math.round((item.count / maxVal) * 100), 2) : 0;
        return (
          <div key={item.key} className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono uppercase tracking-wider text-slate-300">
                {item.key}
              </span>
              <span className="font-mono text-cyan-300">{item.count}</span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800/90">
              {pct > 0 && (
                <div
                  className="h-full rounded-full bg-gradient-to-r from-blue-500 to-cyan-400 transition-all duration-500"
                  style={{ width: `${pct}%` }}
                />
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
