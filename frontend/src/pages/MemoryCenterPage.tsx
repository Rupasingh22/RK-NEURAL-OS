import { useState, type FormEvent } from "react";
import {
  AlertCircle,
  Database,
  HardDrive,
  Loader2,
  Pin,
  PinOff,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { StatCard } from "../components/ui/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import type { MemoryImportance, MemoryRecord, MemoryTier } from "../types/platform";

export function MemoryCenterPage() {
  const {
    memories,
    dataLoading,
    addMemory,
    editMemory,
    removeMemory,
  } = usePlatform();

  const [search, setSearch] = useState("");
  const [newTier, setNewTier] = useState<MemoryTier>("short_term");
  const [newKey, setNewKey] = useState("");
  const [newContent, setNewContent] = useState("");
  const [newImportance, setNewImportance] = useState<MemoryImportance>("medium");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const shortTerm = memories.filter((m) => m.tier === "short_term");
  const longTerm = memories.filter((m) => m.tier === "long_term");

  const matchesQuery = (record: MemoryRecord) => {
    const q = search.toLowerCase();
    return (
      !q ||
      record.memory_key.toLowerCase().includes(q) ||
      record.content.toLowerCase().includes(q) ||
      record.source.toLowerCase().includes(q)
    );
  };

  const filteredShortTerm = shortTerm.filter(matchesQuery);
  const filteredLongTerm = longTerm.filter(matchesQuery);

  const handleAddMemory = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!newKey.trim() || !newContent.trim()) {
      setFormError("Memory key and memory content are required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await addMemory({
        tier: newTier,
        memory_key: newKey.trim(),
        content: newContent.trim(),
        source: "Operator Console",
        importance: newImportance,
        pinned: newTier === "long_term",
        ttl_label: newTier === "short_term" ? "Session · 2h TTL" : "Persistent",
      });
      setNewKey("");
      setNewContent("");
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to persist memory entry."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const purgeUnpinnedShortTerm = async () => {
    const targets = shortTerm.filter((item) => !item.pinned);
    for (const item of targets) {
      await removeMemory(item.id);
    }
  };

  const renderMemoryList = (items: MemoryRecord[], emptyTitle: string) => {
    if (items.length === 0) {
      return (
        <EmptyState
          title={emptyTitle}
          description="No persisted memory entries match your current filter. Add a record above."
        />
      );
    }

    return (
      <div className="space-y-2.5">
        {items.map((item) => (
          <div
            key={item.id}
            className="rounded-xl border border-slate-800/80 bg-obsidian-950/75 p-3.5 transition hover:border-slate-700"
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-cyan-300">
                    {item.memory_key}
                  </span>
                  <StatusBadge
                    variant={
                      item.importance === "high"
                        ? "high"
                        : item.importance === "medium"
                          ? "normal"
                          : "low"
                    }
                    label={item.importance.toUpperCase()}
                  />
                  <span className="rounded border border-slate-700 bg-obsidian-900 px-1.5 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                    {item.scope ?? "global"} · v{item.version ?? 1}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                  {item.content}
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    void editMemory(item.id, { pinned: !item.pinned })
                  }
                  title={item.pinned ? "Unpin memory" : "Pin memory"}
                  aria-label={item.pinned ? "Unpin memory" : "Pin memory"}
                  className={`rounded-lg border p-1.5 transition ${
                    item.pinned
                      ? "border-violet-500/40 bg-violet-500/15 text-violet-300"
                      : "border-slate-800 bg-obsidian-900 text-slate-400 hover:text-white"
                  }`}
                >
                  {item.pinned ? (
                    <Pin className="h-3.5 w-3.5" />
                  ) : (
                    <PinOff className="h-3.5 w-3.5" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => void removeMemory(item.id)}
                  aria-label={`Delete ${item.memory_key}`}
                  className="rounded-lg border border-slate-800 bg-obsidian-900 p-1.5 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/60 pt-2 font-mono text-[10px] text-slate-500">
              <span>{item.source}</span>
              <span>
                {item.ttl_label} · {item.created_at.slice(0, 19).replace("T", " ")}
              </span>
            </div>
          </div>
        ))}
      </div>
    );
  };

  if (dataLoading) {
    return <LoadingState message="Loading Memory Center entries from PostgreSQL..." />;
  }

  return (
    <div className="space-y-6">
      {error && <ErrorState title="Memory Operation Error" message={error} />}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard
          label="Short-Term Memory"
          value={shortTerm.length}
          hint="Persisted short-term records"
          icon={HardDrive}
          tone="cyan"
        />
        <StatCard
          label="Long-Term Memory"
          value={longTerm.length}
          hint="Persisted long-term records"
          icon={Database}
          tone="violet"
        />
        <StatCard
          label="Pinned Records"
          value={memories.filter((m) => m.pinned).length}
          hint="Protected from purge"
          icon={Pin}
          tone="blue"
        />
      </div>

      <PanelCard
        glass
        title="Memory Management Interface"
        subtitle="Persist short-term and long-term memory entries in PostgreSQL"
        action={
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
                aria-hidden="true"
              />
              <input
                id="memory-search"
                name="memory_search"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter memory keys..."
                aria-label="Filter memory keys"
                className="rounded-lg border border-slate-800 bg-obsidian-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
              />
            </div>
            <button
              type="button"
              onClick={() => void purgeUnpinnedShortTerm()}
              className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:bg-amber-500/20"
            >
              Purge Unpinned Short-Term
            </button>
          </div>
        }
      >
        <form
          onSubmit={handleAddMemory}
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-12"
        >
          <select
            id="memory-tier"
            name="memory_tier"
            aria-label="Memory tier"
            value={newTier}
            onChange={(e) => setNewTier(e.target.value as MemoryTier)}
            className="min-w-0 rounded-lg border border-slate-800 bg-obsidian-950 py-2 pl-3 pr-8 text-xs text-white outline-none focus:border-blue-500/60 xl:col-span-2"
          >
            <option value="short_term">Short-Term</option>
            <option value="long_term">Long-Term</option>
          </select>

          <input
            id="memory-key"
            name="memory_key"
            type="text"
            value={newKey}
            onChange={(e) => {
              setNewKey(e.target.value);
              if (formError) setFormError(null);
            }}
            placeholder="e.g., session.focus_rule"
            aria-label="Memory key"
            className="min-w-0 rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60 xl:col-span-3"
          />

          <input
            id="memory-content"
            name="memory_content"
            type="text"
            value={newContent}
            onChange={(e) => {
              setNewContent(e.target.value);
              if (formError) setFormError(null);
            }}
            placeholder="Memory payload or fact statement..."
            aria-label="Memory content"
            className="min-w-0 rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60 sm:col-span-2 xl:col-span-4"
          />

          <select
            id="memory-importance"
            name="memory_importance"
            aria-label="Importance"
            value={newImportance}
            onChange={(e) =>
              setNewImportance(e.target.value as MemoryImportance)
            }
            className="min-w-0 rounded-lg border border-slate-800 bg-obsidian-950 py-2 pl-3 pr-8 text-xs text-white outline-none focus:border-blue-500/60 xl:col-span-2"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex min-w-0 items-center justify-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60 xl:col-span-1"
          >
            {submitting ? (
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5 shrink-0" />
            )}
            <span>Add</span>
          </button>
        </form>
        {formError && (
          <div
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{formError}</span>
          </div>
        )}
      </PanelCard>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PanelCard
          title="Short-Term Memory"
          subtitle="Persisted session context records"
        >
          {renderMemoryList(filteredShortTerm, "Short-Term Memory Empty")}
        </PanelCard>

        <PanelCard
          title="Long-Term Memory"
          subtitle="Persisted durable rules and knowledge entries"
        >
          {renderMemoryList(filteredLongTerm, "Long-Term Memory Empty")}
        </PanelCard>
      </div>
    </div>
  );
}
