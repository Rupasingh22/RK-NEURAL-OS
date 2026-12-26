import { apiRequest } from "./apiClient";
import type {
  AgentAnalytics,
  AnalyticsOverview,
  TaskAnalytics,
} from "../types/platform";

export async function fetchAnalyticsOverview(): Promise<AnalyticsOverview> {
  return apiRequest<AnalyticsOverview>("/analytics/overview");
}

export async function fetchTaskAnalytics(): Promise<TaskAnalytics> {
  return apiRequest<TaskAnalytics>("/analytics/tasks");
}

export async function fetchAgentAnalytics(): Promise<AgentAnalytics> {
  return apiRequest<AgentAnalytics>("/analytics/agents");
}
