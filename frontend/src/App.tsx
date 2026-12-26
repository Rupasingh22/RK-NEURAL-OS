import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { LoadingState } from "./components/ui/StateViews";
import { PlatformProvider, usePlatform } from "./context/PlatformContext";
import { AuthPage } from "./pages/AuthPage";

// Phase 9 route-level code splitting for faster initial load
const OverviewDashboardPage = lazy(() =>
  import("./pages/OverviewDashboardPage").then((m) => ({
    default: m.OverviewDashboardPage,
  }))
);
const AIWorkspacePage = lazy(() =>
  import("./pages/AIWorkspacePage").then((m) => ({
    default: m.AIWorkspacePage,
  }))
);
const AgentCenterPage = lazy(() =>
  import("./pages/AgentCenterPage").then((m) => ({
    default: m.AgentCenterPage,
  }))
);
const TaskOrchestrationPage = lazy(() =>
  import("./pages/TaskOrchestrationPage").then((m) => ({
    default: m.TaskOrchestrationPage,
  }))
);
const KnowledgeHubPage = lazy(() =>
  import("./pages/KnowledgeHubPage").then((m) => ({
    default: m.KnowledgeHubPage,
  }))
);
const MemoryCenterPage = lazy(() =>
  import("./pages/MemoryCenterPage").then((m) => ({
    default: m.MemoryCenterPage,
  }))
);
const ExecutionMonitorPage = lazy(() =>
  import("./pages/ExecutionMonitorPage").then((m) => ({
    default: m.ExecutionMonitorPage,
  }))
);
const AnalyticsPage = lazy(() =>
  import("./pages/AnalyticsPage").then((m) => ({
    default: m.AnalyticsPage,
  }))
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({
    default: m.SettingsPage,
  }))
);

function PlatformRoutes() {
  const { authStatus } = usePlatform();

  if (authStatus === "initializing") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian-950 px-6">
        <div className="w-full max-w-md">
          <LoadingState message="Verifying RK-NEURAL OS operator session..." />
        </div>
      </div>
    );
  }

  if (authStatus === "unauthenticated") {
    return <AuthPage />;
  }

  return (
    <AppShell>
      <Suspense fallback={<LoadingState message="Loading module..." />}>
        <Routes>
          <Route path="/" element={<OverviewDashboardPage />} />
          <Route path="/workspace" element={<AIWorkspacePage />} />
          <Route path="/agents" element={<AgentCenterPage />} />
          <Route path="/orchestration" element={<TaskOrchestrationPage />} />
          <Route path="/knowledge" element={<KnowledgeHubPage />} />
          <Route path="/memory" element={<MemoryCenterPage />} />
          <Route path="/monitor" element={<ExecutionMonitorPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <PlatformProvider>
        <PlatformRoutes />
      </PlatformProvider>
    </BrowserRouter>
  );
}

export default App;
