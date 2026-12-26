import { useEffect, useState } from "react";
import { Bot, CheckCircle2, Cpu, Loader2, Search, Sliders } from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { ModalDrawer } from "../components/ui/ModalDrawer";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import type { AgentRecord, ToolAccessConfig } from "../types/platform";

function clampInt(raw: string, min: number, max: number, fallback: number): number {
  const parsed = Number.parseInt(raw, 10);
  if (Number.isNaN(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}

export function AgentCenterPage() {
  const { agents, dataLoading, saveAgentConfig, toggleAgentStatus } =
    usePlatform();
  const [search, setSearch] = useState("");
  const [filterEnabled, setFilterEnabled] = useState<
    "all" | "enabled" | "disabled"
  >("all");
  const [editingAgentId, setEditingAgentId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const editingAgent = agents.find((a) => a.id === editingAgentId) ?? null;

  const [modelSlot, setModelSlot] = useState("");
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokensInput, setMaxTokensInput] = useState("4096");
  const [concurrencyInput, setConcurrencyInput] = useState("3");
  const [toolAccess, setToolAccess] = useState<ToolAccessConfig>({
    knowledge_search: true,
    memory_read_write: true,
    code_sandbox: false,
    external_connectors: false,
  });

  useEffect(() => {
    if (!editingAgent?.configuration) return;
    setModelSlot(editingAgent.configuration.model_slot);
    setTemperature(editingAgent.configuration.temperature);
    setMaxTokensInput(String(editingAgent.configuration.max_tokens));
    setConcurrencyInput(String(editingAgent.configuration.concurrency_limit));
    setToolAccess(editingAgent.configuration.tool_access);
    setSaveError(null);
  }, [editingAgent]);

  const filteredAgents = agents.filter((agent) => {
    const matchesSearch =
      agent.name.toLowerCase().includes(search.toLowerCase()) ||
      agent.role_title.toLowerCase().includes(search.toLowerCase()) ||
      agent.codename.toLowerCase().includes(search.toLowerCase());
    const matchesFilter =
      filterEnabled === "all"
        ? true
        : filterEnabled === "enabled"
          ? agent.enabled
          : !agent.enabled;
    return matchesSearch && matchesFilter;
  });

  const handleToggleEnabled = async (agent: AgentRecord) => {
    try {
      await toggleAgentStatus(
        agent.id,
        !agent.enabled,
        !agent.enabled ? "standby" : "idle"
      );
    } catch {
      // handled cleanly by state
    }
  };

  const handleSaveConfig = async () => {
    if (!editingAgent) return;
    const nextMaxTokens = clampInt(maxTokensInput, 256, 65536, 4096);
    const nextConcurrency = clampInt(concurrencyInput, 1, 50, 3);
    setMaxTokensInput(String(nextMaxTokens));
    setConcurrencyInput(String(nextConcurrency));

    setSaving(true);
    setSaveError(null);
    try {
      await saveAgentConfig(editingAgent.id, {
        model_slot: modelSlot.trim() || "Unconfigured",
        temperature,
        max_tokens: nextMaxTokens,
        concurrency_limit: nextConcurrency,
        tool_access: toolAccess,
      });
      setEditingAgentId(null);
    } catch (err: unknown) {
      setSaveError(
        err instanceof Error ? err.message : "Failed to save configuration."
      );
    } finally {
      setSaving(false);
    }
  };

  if (dataLoading) {
    return <LoadingState message="Loading agent profiles from PostgreSQL..." />;
  }

  return (
    <div className="space-y-6">
      {/* Search & Filter Toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-sm">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500"
            aria-hidden="true"
          />
          <input
            id="agent-search"
            name="agent_search"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search agents by name, codename, or role..."
            aria-label="Search agents"
            className="w-full rounded-lg border border-slate-800 bg-obsidian-900 py-2 pl-9 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
          />
        </div>

        <div className="inline-flex rounded-lg border border-slate-800 bg-obsidian-900 p-1">
          {(
            [
              { key: "all", label: `All (${agents.length})` },
              {
                key: "enabled",
                label: `Enabled (${agents.filter((a) => a.enabled).length})`,
              },
              {
                key: "disabled",
                label: `Disabled (${agents.filter((a) => !a.enabled).length})`,
              },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setFilterEnabled(tab.key)}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                filterEnabled === tab.key
                  ? "bg-blue-500/20 text-cyan-300"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Agent Cards Grid */}
      {filteredAgents.length === 0 ? (
        <EmptyState
          title="No Matching Agents"
          description="Try clearing your search filter to inspect the core RK-NEURAL OS agents."
          action={
            <button
              type="button"
              onClick={() => {
                setSearch("");
                setFilterEnabled("all");
              }}
              className="rounded-lg border border-slate-700 bg-obsidian-900 px-3 py-1.5 text-xs text-slate-200 hover:border-slate-600"
            >
              Reset Filters
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {filteredAgents.map((agent) => {
            const cfg = agent.configuration;
            return (
              <PanelCard
                key={agent.id}
                glass
                className="flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-gradient-to-br from-blue-500/20 to-violet-500/20 text-cyan-300">
                        <Bot className="h-5 w-5" aria-hidden="true" />
                      </div>
                      <div>
                        <h3 className="text-sm font-semibold text-white">
                          {agent.name}
                        </h3>
                        <p className="font-mono text-[11px] text-cyan-400">
                          {agent.codename} · {agent.role_title}
                        </p>
                      </div>
                    </div>
                    <StatusBadge
                      variant={agent.enabled ? agent.status : "idle"}
                      label={agent.enabled ? agent.status.toUpperCase() : "DISABLED"}
                    />
                  </div>

                  <p className="mt-3.5 text-xs leading-relaxed text-slate-300">
                    {agent.description}
                  </p>

                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {agent.capabilities.map((cap) => (
                      <span
                        key={cap}
                        className="rounded-md border border-slate-800 bg-obsidian-950/80 px-2 py-0.5 text-[11px] text-slate-300"
                      >
                        {cap}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-5 space-y-3 border-t border-slate-800/80 pt-3.5">
                  <div className="grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
                    <div className="rounded-md bg-obsidian-950/70 p-2">
                      <p className="text-slate-500">Temp</p>
                      <p className="mt-0.5 text-slate-200">
                        {cfg ? cfg.temperature.toFixed(2) : "—"}
                      </p>
                    </div>
                    <div className="rounded-md bg-obsidian-950/70 p-2">
                      <p className="text-slate-500">Max Tokens</p>
                      <p className="mt-0.5 text-slate-200">
                        {cfg?.max_tokens ?? "—"}
                      </p>
                    </div>
                    <div className="rounded-md bg-obsidian-950/70 p-2">
                      <p className="text-slate-500">Concurrency</p>
                      <p className="mt-0.5 text-slate-200">
                        {cfg?.concurrency_limit ?? "—"}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => void handleToggleEnabled(agent)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                        agent.enabled
                          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                          : "border-slate-700 bg-obsidian-950 text-slate-400 hover:text-white"
                      }`}
                    >
                      {agent.enabled ? "Enabled" : "Disabled"}
                    </button>

                    <button
                      type="button"
                      onClick={() => setEditingAgentId(agent.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/10 px-3 py-1.5 text-xs font-medium text-blue-300 transition hover:bg-blue-500/20"
                    >
                      <Sliders className="h-3.5 w-3.5" aria-hidden="true" />
                      Configure
                    </button>
                  </div>
                </div>
              </PanelCard>
            );
          })}
        </div>
      )}

      {/* Agent Configuration Drawer */}
      <ModalDrawer
        open={Boolean(editingAgent)}
        onClose={() => setEditingAgentId(null)}
        title={
          editingAgent ? `${editingAgent.name} Configuration` : "Agent Config"
        }
        subtitle={
          editingAgent
            ? `${editingAgent.codename} · ${editingAgent.role_title}`
            : undefined
        }
      >
        {editingAgent && (
          <div className="space-y-5">
            <div className="rounded-lg border border-slate-800 bg-obsidian-950/70 p-3.5 text-xs text-slate-300">
              <div className="flex items-center gap-2 font-medium text-cyan-300">
                <Cpu className="h-4 w-4" />
                PostgreSQL Persisted Configuration
              </div>
              <p className="mt-1 text-slate-400">
                Changes saved here persist in PostgreSQL{" "}
                <code className="font-mono text-slate-300">
                  agent_configurations
                </code>
                . Live LLM inference bindings activate in Phase 4+.
              </p>
            </div>

            {saveError && (
              <ErrorState
                title="Failed to Persist Configuration"
                message={saveError}
              />
            )}

            <div>
              <label
                htmlFor="agent-model-slot"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Assigned Model Tier Slot
              </label>
              <input
                id="agent-model-slot"
                name="model_slot"
                type="text"
                value={modelSlot}
                onChange={(e) => setModelSlot(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <label htmlFor="agent-temp" className="font-medium text-slate-300">
                  Temperature
                </label>
                <span className="font-mono text-cyan-300">
                  {temperature.toFixed(2)}
                </span>
              </div>
              <input
                id="agent-temp"
                name="temperature"
                type="range"
                min={0}
                max={2}
                step={0.05}
                value={temperature}
                onChange={(e) => setTemperature(Number(e.target.value))}
                className="w-full accent-blue-500"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label
                  htmlFor="agent-max-tokens"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Max Token Budget
                </label>
                <input
                  id="agent-max-tokens"
                  name="max_tokens"
                  type="number"
                  min={256}
                  max={65536}
                  step={256}
                  value={maxTokensInput}
                  onChange={(e) => setMaxTokensInput(e.target.value)}
                  onBlur={() =>
                    setMaxTokensInput(
                      String(clampInt(maxTokensInput, 256, 65536, 4096))
                    )
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div>
                <label
                  htmlFor="agent-concurrency"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Concurrency Limit
                </label>
                <input
                  id="agent-concurrency"
                  name="concurrency_limit"
                  type="number"
                  min={1}
                  max={50}
                  value={concurrencyInput}
                  onChange={(e) => setConcurrencyInput(e.target.value)}
                  onBlur={() =>
                    setConcurrencyInput(
                      String(clampInt(concurrencyInput, 1, 50, 3))
                    )
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>
            </div>

            <div>
              <p className="mb-2 text-xs font-medium text-slate-300">
                Capability & Tool Permissions
              </p>
              <div className="space-y-2">
                {(
                  [
                    { key: "knowledge_search", label: "Knowledge Hub Search" },
                    { key: "memory_read_write", label: "Memory Center Read/Write" },
                    { key: "code_sandbox", label: "Isolated Code Sandbox" },
                    { key: "external_connectors", label: "External Connectors" },
                  ] as const
                ).map((perm) => (
                  <label
                    key={perm.key}
                    className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/70 px-3 py-2.5 text-xs"
                  >
                    <span className="text-slate-200">{perm.label}</span>
                    <input
                      id={`agent-tool-${perm.key}`}
                      name={`tool_${perm.key}`}
                      type="checkbox"
                      checked={Boolean(toolAccess[perm.key])}
                      onChange={() =>
                        setToolAccess((prev) => ({
                          ...prev,
                          [perm.key]: !prev[perm.key],
                        }))
                      }
                      className="h-4 w-4 accent-blue-500"
                    />
                  </label>
                ))}
              </div>
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-slate-800 pt-4">
              <button
                type="button"
                onClick={() => setEditingAgentId(null)}
                className="rounded-lg border border-slate-700 bg-obsidian-950 px-3 py-2 text-xs text-slate-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleSaveConfig()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
              >
                {saving ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                Save Configuration
              </button>
            </div>
          </div>
        )}
      </ModalDrawer>
    </div>
  );
}
