import { useState, type FormEvent } from "react";
import { AlertCircle, Cpu, Loader2, Lock, Mail, Building2, User } from "lucide-react";
import { envConfig } from "../config/env";
import { usePlatform } from "../context/PlatformContext";

export function AuthPage() {
  const { login, register, healthState, refreshHealth } = usePlatform();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [organization, setOrganization] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);

    if (!email.trim() || !password) {
      setError("Email and password are required.");
      return;
    }

    if (mode === "register" && fullName.trim().length < 2) {
      setError("Full name must be at least 2 characters.");
      return;
    }

    if (mode === "register" && password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "login") {
        await login({ email: email.trim(), password });
      } else {
        await register({
          email: email.trim(),
          password,
          full_name: fullName.trim(),
          organization: organization.trim() || undefined,
        });
      }
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Authentication request failed."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="neural-grid-bg flex min-h-screen flex-col items-center justify-center bg-obsidian-950 px-4 py-10 text-slate-100">
      <div className="w-full max-w-md space-y-6">
        {/* Brand Header */}
        <div className="flex flex-col items-center text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-blue-500/40 bg-gradient-to-br from-blue-600/30 via-violet-600/25 to-cyan-500/20 text-cyan-300 shadow-glow">
            <Cpu className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-xl font-semibold tracking-tight text-white">
            {envConfig.appName}
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Autonomous Multi-Agent Intelligence and Execution Platform
          </p>

          <button
            type="button"
            onClick={refreshHealth}
            className={`mt-3 inline-flex items-center gap-2 rounded-full border px-3 py-1 font-mono text-[11px] transition ${
              healthState.kind === "connected"
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : healthState.kind === "loading"
                  ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                healthState.kind === "connected"
                  ? "bg-emerald-400"
                  : healthState.kind === "loading"
                    ? "animate-pulse bg-cyan-400"
                    : "bg-amber-400"
              }`}
            />
            {healthState.kind === "connected"
              ? `API Online · DB ${healthState.data.database ?? "connected"}`
              : healthState.kind === "loading"
                ? "Checking FastAPI Kernel..."
                : "Backend Offline (Click to Retry)"}
          </button>
        </div>

        {/* Auth Card */}
        <div className="rounded-2xl border border-slate-800/90 bg-obsidian-900/90 p-6 shadow-2xl backdrop-blur-md">
          <div className="mb-5 grid grid-cols-2 gap-1 rounded-xl border border-slate-800 bg-obsidian-950 p-1">
            {(
              [
                { key: "login", label: "Sign In" },
                { key: "register", label: "Create Account" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => {
                  setMode(tab.key);
                  setError(null);
                }}
                className={`rounded-lg py-2 text-xs font-medium transition ${
                  mode === tab.key
                    ? "bg-blue-500/20 text-cyan-200"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label
                    htmlFor="auth-full-name"
                    className="mb-1.5 block text-xs font-medium text-slate-300"
                  >
                    Full Name
                  </label>
                  <div className="relative">
                    <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                    <input
                      id="auth-full-name"
                      name="full_name"
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Ada Lovelace"
                      className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-2.5 pl-9 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="auth-org"
                    className="mb-1.5 block text-xs font-medium text-slate-300"
                  >
                    Organization (Optional)
                  </label>
                  <div className="relative">
                    <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                    <input
                      id="auth-org"
                      name="organization"
                      type="text"
                      value={organization}
                      onChange={(e) => setOrganization(e.target.value)}
                      placeholder="Enterprise Research Labs"
                      className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-2.5 pl-9 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
                    />
                  </div>
                </div>
              </>
            )}

            <div>
              <label
                htmlFor="auth-email"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Operator Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                <input
                  id="auth-email"
                  name="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="operator@rk-neural.dev"
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-2.5 pl-9 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="auth-password"
                className="mb-1.5 block text-xs font-medium text-slate-300"
              >
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                <input
                  id="auth-password"
                  name="password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={
                    mode === "register" ? "Minimum 8 characters" : "Enter password"
                  }
                  className="w-full rounded-lg border border-slate-800 bg-obsidian-950 py-2.5 pl-9 pr-3 text-xs text-white placeholder-slate-500 outline-none focus:border-blue-500/60"
                />
              </div>
            </div>

            {error && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2.5 text-xs text-rose-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-blue-500/40 bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2.5 text-xs font-semibold text-white shadow-glow transition hover:brightness-110 disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === "login" ? "Authenticate & Enter OS" : "Register Operator Account"}
            </button>
          </form>
        </div>

        <p className="text-center font-mono text-[11px] text-slate-500">
          Argon2id + JWT Session Protection · PostgreSQL Persistence Active
        </p>
      </div>
    </div>
  );
}
