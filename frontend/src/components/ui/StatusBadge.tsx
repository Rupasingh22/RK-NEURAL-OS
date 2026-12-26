type BadgeVariant =
  | "healthy"
  | "active"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "queued"
  | "draft"
  | "idle"
  | "standby"
  | "info"
  | "warn"
  | "error"
  | "low"
  | "normal"
  | "high"
  | "critical";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  healthy: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  active: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  running: "border-blue-500/30 bg-blue-500/15 text-blue-300",
  queued: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  draft: "border-slate-600/50 bg-slate-800/70 text-slate-300",
  idle: "border-slate-700 bg-slate-800/70 text-slate-300",
  standby: "border-indigo-500/30 bg-indigo-500/10 text-indigo-300",
  failed: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  cancelled: "border-slate-600/50 bg-slate-800/70 text-slate-400",
  error: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  critical: "border-rose-500/40 bg-rose-500/15 text-rose-200",
  warn: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  high: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  info: "border-blue-500/30 bg-blue-500/10 text-blue-300",
  normal: "border-cyan-500/25 bg-cyan-500/10 text-cyan-300",
  low: "border-slate-700 bg-slate-800/70 text-slate-300",
};

interface StatusBadgeProps {
  variant: BadgeVariant;
  label?: string;
  pulse?: boolean;
}

export function StatusBadge({
  variant,
  label,
  pulse = false,
}: StatusBadgeProps) {
  const text = label ?? variant.toUpperCase();
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium tracking-wide ${VARIANT_CLASSES[variant]}`}
    >
      {pulse && (
        <span className="relative flex h-1.5 w-1.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-current opacity-75" />
          <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
        </span>
      )}
      {text}
    </span>
  );
}
