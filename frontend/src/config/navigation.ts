import type { LucideIcon } from "lucide-react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  Database,
  GitBranch,
  LayoutDashboard,
  Settings,
  TerminalSquare,
} from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  shortLabel: string;
  description: string;
  icon: LucideIcon;
  section: "Command" | "Intelligence" | "Operations" | "System";
}

export const NAV_ITEMS: NavItem[] = [
  {
    path: "/",
    label: "Overview Dashboard",
    shortLabel: "Overview",
    description: "Platform telemetry, live API health, and system readiness",
    icon: LayoutDashboard,
    section: "Command",
  },
  {
    path: "/workspace",
    label: "AI Workspace",
    shortLabel: "Workspace",
    description: "Task specification, priority staging, and execution output shell",
    icon: TerminalSquare,
    section: "Command",
  },
  {
    path: "/agents",
    label: "Agent Center",
    shortLabel: "Agents",
    description: "Autonomous agent roster, capabilities, and configuration profiles",
    icon: Bot,
    section: "Intelligence",
  },
  {
    path: "/orchestration",
    label: "Task Orchestration",
    shortLabel: "Orchestration",
    description: "Multi-stage execution pipeline, DAG flow, and agent assignment",
    icon: GitBranch,
    section: "Intelligence",
  },
  {
    path: "/knowledge",
    label: "Knowledge Hub",
    shortLabel: "Knowledge",
    description: "Enterprise document repository, search, and ingestion staging",
    icon: BookOpen,
    section: "Intelligence",
  },
  {
    path: "/memory",
    label: "Memory Center",
    shortLabel: "Memory",
    description: "Short-term working context and long-term semantic memory store",
    icon: Database,
    section: "Intelligence",
  },
  {
    path: "/monitor",
    label: "Execution Monitor",
    shortLabel: "Monitor",
    description: "Task execution stream, structured logs, and error diagnostics",
    icon: Activity,
    section: "Operations",
  },
  {
    path: "/analytics",
    label: "Analytics",
    shortLabel: "Analytics",
    description: "Agent performance metrics, completion ratios, and throughput trends",
    icon: BarChart3,
    section: "Operations",
  },
  {
    path: "/settings",
    label: "Settings",
    shortLabel: "Settings",
    description: "Workspace preferences, appearance, staged AI config, and diagnostics",
    icon: Settings,
    section: "System",
  },
];

export const NAV_SECTIONS: NavItem["section"][] = [
  "Command",
  "Intelligence",
  "Operations",
  "System",
];
