import { useEffect, useState } from "react";
import {
  Check,
  Loader2,
  Palette,
  RefreshCw,
  Server,
  Shield,
  Sliders,
  Trash2,
} from "lucide-react";
import { PanelCard } from "../components/ui/Card";
import { ErrorState } from "../components/ui/StateViews";
import { StatusBadge } from "../components/ui/StatusBadge";
import { usePlatform } from "../context/PlatformContext";
import type { AccentTheme, TaskPriority } from "../types/platform";

type SettingsTab = "general" | "appearance" | "ai" | "system";

const PALETTE_ACTIVE_CLASSES: Record<AccentTheme, string> = {
  blue: "border-blue-500/50 bg-blue-500/15 text-white",
  violet: "border-violet-500/50 bg-violet-500/15 text-white",
  cyan: "border-cyan-500/50 bg-cyan-500/15 text-white",
};

function clampInt(raw: string, min: number, max: number, fallback: number): number {
  const parsed = Number.parseInt(raw, 10);
  if (Number.isNaN(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}

export function SettingsPage() {
  const {
    user,
    preferences,
    updateProfile,
    deleteAccount,
    healthState,
    refreshHealth,
  } = usePlatform();

  const [activeTab, setActiveTab] = useState<SettingsTab>("general");
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [organization, setOrganization] = useState(user?.organization ?? "");
  const [providerSlot, setProviderSlot] = useState(
    preferences.default_provider_slot
  );
  const [maxAgentHopsInput, setMaxAgentHopsInput] = useState(
    String(preferences.max_agent_hops)
  );
  const [healthPollInput, setHealthPollInput] = useState(
    String(preferences.health_poll_seconds)
  );
  const [logRetentionInput, setLogRetentionInput] = useState(
    String(preferences.log_retention_days)
  );
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setFullName(user?.full_name ?? "");
    setOrganization(user?.organization ?? "");
  }, [user]);

  useEffect(() => {
    setProviderSlot(preferences.default_provider_slot);
    setMaxAgentHopsInput(String(preferences.max_agent_hops));
    setHealthPollInput(String(preferences.health_poll_seconds));
    setLogRetentionInput(String(preferences.log_retention_days));
  }, [preferences]);

  const persistUpdate = async (
    payload: Parameters<typeof updateProfile>[0]
  ) => {
    setSaving(true);
    setError(null);
    try {
      await updateProfile(payload);
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 1800);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to save settings."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorState title="Settings Save Error" message={error} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-obsidian-900 p-1">
          {(
            [
              { key: "general", label: "General", icon: Sliders },
              { key: "appearance", label: "Appearance", icon: Palette },
              { key: "ai", label: "AI Configuration", icon: Shield },
              { key: "system", label: "System Preferences", icon: Server },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  activeTab === tab.key
                    ? "bg-blue-500/20 text-cyan-300"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          {saving && (
            <span className="inline-flex items-center gap-1 font-mono text-xs text-cyan-300">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Saving to PostgreSQL...
            </span>
          )}
          {savedNotice && !saving && (
            <span className="inline-flex items-center gap-1 font-mono text-xs text-emerald-300">
              <Check className="h-3.5 w-3.5" />
              Saved to PostgreSQL
            </span>
          )}
        </div>
      </div>

      {/* Tab 1: General & Profile Settings */}
      {activeTab === "general" && (
        <div className="space-y-6">
          <PanelCard
            glass
            title="General Profile & Workspace Settings"
            subtitle="Authenticated operator profile and workspace defaults persisted in PostgreSQL"
          >
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label
                  htmlFor="workspace-name"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Canonical System Name (Locked)
                </label>
                <input
                  id="workspace-name"
                  name="workspace_name"
                  type="text"
                  readOnly
                  value={preferences.workspace_name}
                  className="w-full cursor-not-allowed rounded-lg border border-slate-800 bg-obsidian-950/70 px-3 py-2 font-mono text-xs text-cyan-300"
                />
              </div>

              <div>
                <label
                  htmlFor="operator-email"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Operator Email
                </label>
                <input
                  id="operator-email"
                  name="operator_email"
                  type="text"
                  readOnly
                  value={user?.email ?? ""}
                  className="w-full cursor-not-allowed rounded-lg border border-slate-800 bg-obsidian-950/70 px-3 py-2 font-mono text-xs text-slate-300"
                />
              </div>

              <div>
                <label
                  htmlFor="operator-full-name"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Full Name
                </label>
                <input
                  id="operator-full-name"
                  name="full_name"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div>
                <label
                  htmlFor="org-name"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Organization
                </label>
                <input
                  id="org-name"
                  name="organization"
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div>
                <label
                  htmlFor="default-priority"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Default Workspace Task Priority
                </label>
                <select
                  id="default-priority"
                  name="default_priority"
                  value={preferences.default_priority}
                  onChange={(e) =>
                    void persistUpdate({
                      preferences: {
                        default_priority: e.target.value as TaskPriority,
                      },
                    })
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                >
                  <option value="low">Low</option>
                  <option value="normal">Normal</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="telemetry-mode"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Telemetry Mode
                </label>
                <select
                  id="telemetry-mode"
                  name="telemetry_mode"
                  value={preferences.telemetry_mode}
                  onChange={(e) =>
                    void persistUpdate({
                      preferences: {
                        telemetry_mode: e.target.value as
                          | "strict-local"
                          | "standard",
                      },
                    })
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-white outline-none focus:border-blue-500/60"
                >
                  <option value="strict-local">Strict Local Only</option>
                  <option value="standard">Standard Enterprise Diagnostics</option>
                </select>
              </div>
            </div>

            <div className="mt-4 flex justify-end border-t border-slate-800/80 pt-4">
              <button
                type="button"
                disabled={saving}
                onClick={() =>
                  void persistUpdate({
                    full_name: fullName.trim() || user?.full_name,
                    organization: organization.trim() || null,
                  })
                }
                className="rounded-lg border border-blue-500/40 bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
              >
                Save Profile Details
              </button>
            </div>
          </PanelCard>

          <PanelCard
            title="Account Lifecycle"
            subtitle="Permanently delete this operator account and all isolated records"
          >
            {!confirmDelete ? (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete My Account
              </button>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs text-rose-200">
                  This permanently removes your account, tasks, documents, and memories.
                </span>
                <button
                  type="button"
                  onClick={() => void deleteAccount()}
                  className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                >
                  Confirm Permanent Delete
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmDelete(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                >
                  Cancel
                </button>
              </div>
            )}
          </PanelCard>
        </div>
      )}

      {/* Tab 2: Appearance Settings */}
      {activeTab === "appearance" && (
        <PanelCard
          glass
          title="Appearance & Surface Controls"
          subtitle="Persisted UI accent, density, and glass surface preferences"
        >
          <div className="space-y-5">
            <div>
              <p className="mb-2 text-xs font-medium text-slate-300">
                Navigation Accent Palette
              </p>
              <div className="grid grid-cols-3 gap-3 sm:max-w-md">
                {(
                  [
                    { key: "blue", label: "Neural Blue", swatch: "bg-blue-500" },
                    { key: "violet", label: "Quantum Violet", swatch: "bg-violet-500" },
                    { key: "cyan", label: "Optic Cyan", swatch: "bg-cyan-400" },
                  ] as { key: AccentTheme; label: string; swatch: string }[]
                ).map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() =>
                      void persistUpdate({
                        preferences: { accent_theme: item.key },
                      })
                    }
                    className={`flex items-center gap-2 rounded-lg border px-3 py-2.5 text-xs font-medium transition ${
                      preferences.accent_theme === item.key
                        ? PALETTE_ACTIVE_CLASSES[item.key]
                        : "border-slate-800 bg-obsidian-950 text-slate-300 hover:border-slate-700"
                    }`}
                  >
                    <span className={`h-3 w-3 rounded-full ${item.swatch}`} />
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {(
                [
                  {
                    key: "glass_effects",
                    label: "Glass Surface Effects",
                    desc: "Subtle backdrop blur on panels and header",
                  },
                  {
                    key: "compact_density",
                    label: "Compact Panel Density",
                    desc: "Tighter internal card spacing",
                  },
                  {
                    key: "reduced_motion",
                    label: "Reduced Micro-Motion",
                    desc: "Minimize transition motion across views",
                  },
                ] as const
              ).map((toggle) => {
                const checked = preferences[toggle.key];
                return (
                  <label
                    key={toggle.key}
                    className="flex cursor-pointer items-start justify-between gap-3 rounded-lg border border-slate-800 bg-obsidian-950/75 p-3.5"
                  >
                    <div>
                      <p className="text-xs font-medium text-white">
                        {toggle.label}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-400">
                        {toggle.desc}
                      </p>
                    </div>
                    <input
                      id={`appearance-${toggle.key}`}
                      name={toggle.key}
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        void persistUpdate({
                          preferences: { [toggle.key]: !checked },
                        })
                      }
                      className="mt-0.5 h-4 w-4 accent-blue-500"
                    />
                  </label>
                );
              })}
            </div>
          </div>
        </PanelCard>
      )}

      {/* Tab 3: AI Configuration Interface */}
      {activeTab === "ai" && (
        <PanelCard
          glass
          title="AI & Orchestration Configuration (Staged)"
          subtitle="Persisted guardrails for Phase 4+ LangGraph & LLM integration — no external AI keys active"
          action={<StatusBadge variant="standby" label="PHASE 4+ STAGED" />}
        >
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label
                  htmlFor="ai-provider-slot"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Provider Binding Slot
                </label>
                <input
                  id="ai-provider-slot"
                  name="default_provider_slot"
                  type="text"
                  value={providerSlot}
                  onChange={(e) => setProviderSlot(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 text-xs text-slate-200 outline-none focus:border-blue-500/60"
                />
              </div>

              <div>
                <label
                  htmlFor="ai-max-hops"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Max Autonomous Graph Hops
                </label>
                <input
                  id="ai-max-hops"
                  name="max_agent_hops"
                  type="number"
                  min={1}
                  max={50}
                  value={maxAgentHopsInput}
                  onChange={(e) => setMaxAgentHopsInput(e.target.value)}
                  onBlur={() =>
                    setMaxAgentHopsInput(
                      String(clampInt(maxAgentHopsInput, 1, 50, 8))
                    )
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  const nextMaxHops = clampInt(maxAgentHopsInput, 1, 50, 8);
                  setMaxAgentHopsInput(String(nextMaxHops));
                  void persistUpdate({
                    preferences: {
                      default_provider_slot:
                        providerSlot.trim() || "Unconfigured (Staged for Phase 4)",
                      max_agent_hops: nextMaxHops,
                    },
                  });
                }}
                className="rounded-lg border border-blue-500/40 bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
              >
                Save AI Parameters
              </button>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/75 p-3.5 text-xs">
                <div>
                  <p className="font-medium text-white">
                    Enforce Verification Agent Gate
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Require VERIF-05 approval prior to task completion
                  </p>
                </div>
                <input
                  id="require-verification-gate"
                  name="require_verification_gate"
                  type="checkbox"
                  checked={preferences.require_verification_gate}
                  onChange={() =>
                    void persistUpdate({
                      preferences: {
                        require_verification_gate:
                          !preferences.require_verification_gate,
                      },
                    })
                  }
                  className="h-4 w-4 accent-blue-500"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/75 p-3.5 text-xs">
                <div>
                  <p className="font-medium text-white">
                    Strict Output Schema Validation
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Validate agent handoff payloads against Pydantic contracts
                  </p>
                </div>
                <input
                  id="strict-schema-validation"
                  name="strict_schema_validation"
                  type="checkbox"
                  checked={preferences.strict_schema_validation}
                  onChange={() =>
                    void persistUpdate({
                      preferences: {
                        strict_schema_validation:
                          !preferences.strict_schema_validation,
                      },
                    })
                  }
                  className="h-4 w-4 accent-blue-500"
                />
              </label>
            </div>
          </div>
        </PanelCard>
      )}

      {/* Tab 4: System Preferences & Backend Diagnostics */}
      {activeTab === "system" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <PanelCard
            title="System Preferences"
            subtitle="Persisted polling cadence and retention controls"
          >
            <div className="space-y-4">
              <div>
                <label
                  htmlFor="health-poll-sec"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Backend Health Poll Interval (seconds)
                </label>
                <input
                  id="health-poll-sec"
                  name="health_poll_seconds"
                  type="number"
                  min={10}
                  max={300}
                  value={healthPollInput}
                  onChange={(e) => setHealthPollInput(e.target.value)}
                  onBlur={() =>
                    setHealthPollInput(
                      String(clampInt(healthPollInput, 10, 300, 30))
                    )
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div>
                <label
                  htmlFor="log-retention"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Execution Log Retention Window (days)
                </label>
                <input
                  id="log-retention"
                  name="log_retention_days"
                  type="number"
                  min={1}
                  max={365}
                  value={logRetentionInput}
                  onChange={(e) => setLogRetentionInput(e.target.value)}
                  onBlur={() =>
                    setLogRetentionInput(
                      String(clampInt(logRetentionInput, 1, 365, 30))
                    )
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 px-3 py-2 font-mono text-xs text-white outline-none focus:border-blue-500/60"
                />
              </div>

              <div className="flex justify-end border-t border-slate-800/80 pt-3">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    const nextPoll = clampInt(healthPollInput, 10, 300, 30);
                    const nextRetention = clampInt(logRetentionInput, 1, 365, 30);
                    setHealthPollInput(String(nextPoll));
                    setLogRetentionInput(String(nextRetention));
                    void persistUpdate({
                      preferences: {
                        health_poll_seconds: nextPoll,
                        log_retention_days: nextRetention,
                      },
                    });
                  }}
                  className="rounded-lg border border-blue-500/40 bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
                >
                  Save System Preferences
                </button>
              </div>
            </div>
          </PanelCard>

          <PanelCard
            title="Live Backend Health Diagnostics"
            subtitle="Direct connection telemetry to FastAPI /api/v1/health"
            action={
              <button
                type="button"
                onClick={refreshHealth}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-obsidian-950 px-2.5 py-1 text-xs text-slate-200 hover:border-blue-500/40"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Probe Now
              </button>
            }
          >
            <div className="space-y-2.5 font-mono text-xs">
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/75 px-3 py-2.5">
                <span className="text-slate-400">Status</span>
                <StatusBadge
                  variant={
                    healthState.kind === "connected"
                      ? "healthy"
                      : healthState.kind === "loading"
                        ? "info"
                        : "error"
                  }
                  label={healthState.kind.toUpperCase()}
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/75 px-3 py-2.5">
                <span className="text-slate-400">Service</span>
                <span className="text-white">
                  {healthState.kind === "connected"
                    ? healthState.data.service
                    : "RK-NEURAL OS"}
                </span>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-obsidian-950/75 px-3 py-2.5">
                <span className="text-slate-400">Database</span>
                <span className="text-emerald-300">
                  {healthState.kind === "connected"
                    ? healthState.data.database ?? "connected"
                    : "Unavailable"}
                </span>
              </div>
            </div>
          </PanelCard>
        </div>
      )}
    </div>
  );
}
