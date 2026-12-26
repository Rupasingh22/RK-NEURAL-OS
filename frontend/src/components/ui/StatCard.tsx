import type { LucideIcon } from "lucide-react";

type AccentTone = "blue" | "violet" | "cyan" | "emerald" | "rose" | "amber";

interface StatCardProps {
  label: string;
  value: string | number;
  hint: string;
  icon: LucideIcon;
  tone?: AccentTone;
}

const TONE_MAP: Record<AccentTone, string> = {
  blue: "border-blue-500/25 bg-blue-500/10 text-blue-400",
  violet: "border-violet-500/25 bg-violet-500/10 text-violet-400",
  cyan: "border-cyan-500/25 bg-cyan-500/10 text-cyan-400",
  emerald: "border-emerald-500/25 bg-emerald-500/10 text-emerald-400",
  rose: "border-rose-500/25 bg-rose-500/10 text-rose-400",
  amber: "border-amber-500/25 bg-amber-500/10 text-amber-400",
};

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = "blue",
}: StatCardProps) {
  return (
    <div className="group rounded-xl border border-slate-800/80 bg-obsidian-900/90 p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-slate-700">
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
          {label}
        </span>
        <span
          className={`flex h-8 w-8 items-center justify-center rounded-lg border ${TONE_MAP[tone]}`}
        >
          <Icon className="h-4 w-4" aria-hidden="true" />
        </span>
      </div>
      <p className="mt-3 font-mono text-2xl font-semibold tracking-tight text-white">
        {value}
      </p>
      <p className="mt-1 text-xs text-slate-400">{hint}</p>
    </div>
  );
}
