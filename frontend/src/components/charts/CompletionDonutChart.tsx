interface CompletionSegment {
  label: string;
  value: number;
  color: string;
  dotClass: string;
}

interface CompletionDonutChartProps {
  segments: CompletionSegment[];
  centerLabel: string;
  centerValue: string | number;
}

export function CompletionDonutChart({
  segments,
  centerLabel,
  centerValue,
}: CompletionDonutChartProps) {
  const total = Math.max(
    segments.reduce((sum, item) => sum + item.value, 0),
    1
  );
  const radius = 52;
  const circumference = 2 * Math.PI * radius;

  let accumulatedOffset = 0;

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <div className="relative h-36 w-36 shrink-0">
        <svg viewBox="0 0 140 140" className="h-full w-full -rotate-90">
          <circle
            cx="70"
            cy="70"
            r={radius}
            fill="none"
            stroke="rgba(30, 41, 59, 0.8)"
            strokeWidth="14"
          />
          {segments.map((segment) => {
            const fraction = segment.value / total;
            const dashLength = fraction * circumference;
            const dashOffset = -accumulatedOffset;
            accumulatedOffset += dashLength;

            return (
              <circle
                key={segment.label}
                cx="70"
                cy="70"
                r={radius}
                fill="none"
                stroke={segment.color}
                strokeWidth="14"
                strokeDasharray={`${dashLength} ${circumference}`}
                strokeDashoffset={dashOffset}
                strokeLinecap="butt"
              />
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="font-mono text-xl font-semibold text-white">
            {centerValue}
          </span>
          <span className="text-[10px] uppercase tracking-wider text-slate-400">
            {centerLabel}
          </span>
        </div>
      </div>

      <div className="w-full space-y-2">
        {segments.map((segment) => {
          const pct = Math.round((segment.value / total) * 100);
          return (
            <div
              key={segment.label}
              className="flex items-center justify-between text-xs"
            >
              <span className="flex items-center gap-2 text-slate-300">
                <span className={`h-2.5 w-2.5 rounded-full ${segment.dotClass}`} />
                {segment.label}
              </span>
              <span className="font-mono text-slate-400">
                {segment.value}{" "}
                <span className="text-slate-500">({pct}%)</span>
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
