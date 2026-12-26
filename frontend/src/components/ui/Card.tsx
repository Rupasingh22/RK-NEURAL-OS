import type { ReactNode } from "react";
import { usePlatform } from "../../context/PlatformContext";

interface PanelCardProps {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  glass?: boolean;
}

export function PanelCard({
  title,
  subtitle,
  action,
  children,
  className = "",
  glass = false,
}: PanelCardProps) {
  const { preferences } = usePlatform();
  const useGlass = glass && preferences.glass_effects;
  const padding = preferences.compact_density ? "p-4" : "p-5";

  return (
    <section
      className={`rounded-xl border border-slate-800/80 ${
        useGlass
          ? "bg-obsidian-850/65 backdrop-blur-md"
          : "bg-obsidian-900/90"
      } shadow-sm transition-colors duration-200 hover:border-slate-700/80 ${padding} ${className}`}
    >
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3 border-b border-slate-800/70 pb-3.5">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>
            )}
          </div>
          {action && <div className="flex items-center gap-2">{action}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
