import { useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";
import {
  ChevronLeft,
  ChevronRight,
  Cpu,
  LogOut,
  Menu,
  RefreshCw,
  X,
} from "lucide-react";
import { NAV_ITEMS, NAV_SECTIONS } from "../../config/navigation";
import { envConfig } from "../../config/env";
import { usePlatform } from "../../context/PlatformContext";
import type { AccentTheme } from "../../types/platform";

const ACCENT_ACTIVE_CLASSES: Record<AccentTheme, string> = {
  blue: "border-blue-500/40 bg-blue-500/15 text-white shadow-glow",
  violet: "border-violet-500/40 bg-violet-500/15 text-white shadow-glow-violet",
  cyan: "border-cyan-500/40 bg-cyan-500/15 text-white shadow-glow",
};

const ACCENT_ICON_CLASSES: Record<AccentTheme, string> = {
  blue: "text-blue-400",
  violet: "text-violet-400",
  cyan: "text-cyan-400",
};

export function AppShell({ children }: { children: ReactNode }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const { healthState, refreshHealth, preferences, user, logout } = usePlatform();

  const currentNav =
    NAV_ITEMS.find((item) => item.path === location.pathname) ?? NAV_ITEMS[0];

  const accent = preferences.accent_theme;

  const renderNavContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between gap-2 border-b border-slate-800/80 px-3.5">
        <div className="flex min-w-0 items-center gap-2 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-blue-500/35 bg-gradient-to-br from-blue-600/30 via-violet-600/25 to-cyan-500/20 text-cyan-300">
            <Cpu className="h-5 w-5" aria-hidden="true" />
          </div>
          {(!sidebarCollapsed || isMobile) && (
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-wide text-white">
                {envConfig.appName}
              </p>
              <p className="whitespace-nowrap font-mono text-[10px] uppercase tracking-[0.02em] text-slate-400">
                Phase 3 · Persistent OS
              </p>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={() => setSidebarCollapsed((prev) => !prev)}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-lg border border-slate-800 bg-obsidian-950 p-1 text-slate-400 transition hover:border-slate-700 hover:text-white lg:inline-flex"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-3.5 w-3.5" />
            ) : (
              <ChevronLeft className="h-3.5 w-3.5" />
            )}
          </button>
        )}
      </div>

      <nav
        aria-label="Primary Navigation"
        className="flex-1 space-y-5 overflow-y-auto px-3 py-4"
      >
        {NAV_SECTIONS.map((section) => {
          const sectionItems = NAV_ITEMS.filter(
            (item) => item.section === section
          );
          return (
            <div key={section}>
              {(!sidebarCollapsed || isMobile) && (
                <p className="mb-1.5 px-2.5 font-mono text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                  {section}
                </p>
              )}
              <div className="space-y-1">
                {sectionItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      end={item.path === "/"}
                      onClick={() => setMobileMenuOpen(false)}
                      title={sidebarCollapsed && !isMobile ? item.label : undefined}
                      className={({ isActive }) =>
                        `flex items-center gap-3 rounded-lg border px-2.5 py-2 text-xs font-medium transition-all duration-150 ${
                          isActive
                            ? ACCENT_ACTIVE_CLASSES[accent]
                            : "border-transparent text-slate-400 hover:border-slate-800 hover:bg-slate-900/70 hover:text-slate-100"
                        }`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <Icon
                            className={`h-4 w-4 shrink-0 ${
                              isActive
                                ? ACCENT_ICON_CLASSES[accent]
                                : "text-slate-400"
                            }`}
                            aria-hidden="true"
                          />
                          {(!sidebarCollapsed || isMobile) && (
                            <span className="truncate">{item.label}</span>
                          )}
                        </>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          );
        })}
      </nav>

      <div className="space-y-2.5 border-t border-slate-800/80 p-3">
        {(!sidebarCollapsed || isMobile) && user && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-obsidian-950/75 px-2.5 py-2">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-slate-200">
                {user.full_name}
              </p>
              <p className="truncate font-mono text-[10px] text-slate-400">
                {user.email}
              </p>
            </div>
            <button
              type="button"
              onClick={() => void logout()}
              title="Sign out"
              aria-label="Sign out"
              className="shrink-0 rounded-md border border-slate-800 bg-obsidian-900 p-1.5 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {(!sidebarCollapsed || isMobile) && (
          <div className="rounded-lg border border-slate-800 bg-obsidian-950/70 p-2.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-slate-400">FastAPI Kernel</span>
              <span
                className={`font-mono font-medium ${
                  healthState.kind === "connected"
                    ? "text-emerald-400"
                    : healthState.kind === "loading"
                      ? "text-cyan-400"
                      : "text-amber-400"
                }`}
              >
                {healthState.kind === "connected"
                  ? "ONLINE"
                  : healthState.kind === "loading"
                    ? "SYNCING"
                    : "OFFLINE"}
              </span>
            </div>
            <p className="mt-1 truncate font-mono text-[10px] text-slate-500">
              {healthState.kind === "connected"
                ? `v${healthState.data.version} · DB ${healthState.data.database ?? "connected"}`
                : "/api/v1/health"}
            </p>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="neural-grid-bg flex min-h-screen bg-obsidian-950 text-slate-100">
      <aside
        className={`hidden shrink-0 border-r border-slate-800/80 bg-obsidian-900/95 transition-all duration-200 lg:block ${
          sidebarCollapsed ? "w-[72px]" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{renderNavContent(false)}</div>
      </aside>

      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-50 flex bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={() => setMobileMenuOpen(false)}
        >
          <aside
            className="h-full w-72 border-r border-slate-800 bg-obsidian-900"
            onClick={(event) => event.stopPropagation()}
          >
            {renderNavContent(true)}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header
          className={`sticky top-0 z-30 border-b border-slate-800/80 px-4 py-3 sm:px-6 ${
            preferences.glass_effects
              ? "bg-obsidian-900/75 backdrop-blur-md"
              : "bg-obsidian-900"
          }`}
        >
          <div className="flex items-center justify-between gap-4">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Open navigation menu"
                className="inline-flex rounded-lg border border-slate-800 bg-obsidian-950 p-2 text-slate-300 hover:border-slate-700 hover:text-white lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="min-w-0">
                <h1 className="truncate text-base font-semibold tracking-tight text-white sm:text-lg">
                  {currentNav.label}
                </h1>
                <p className="hidden truncate text-xs text-slate-400 sm:block">
                  {currentNav.description}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-2.5">
              <div
                className={`hidden items-center gap-2 rounded-full border px-3 py-1 text-xs sm:inline-flex ${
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
                <span className="font-mono text-[11px]">
                  {healthState.kind === "connected"
                    ? `API Online (${healthState.data.version})`
                    : healthState.kind === "loading"
                      ? "Checking API..."
                      : "API Unreachable"}
                </span>
              </div>

              <button
                type="button"
                onClick={refreshHealth}
                title="Refresh backend health check"
                aria-label="Refresh backend health check"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-obsidian-950 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:text-white"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${
                    healthState.kind === "loading" ? "animate-spin" : ""
                  }`}
                  aria-hidden="true"
                />
                <span className="hidden md:inline">Ping API</span>
              </button>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6">
          {children}
        </main>
      </div>
    </div>
  );
}
