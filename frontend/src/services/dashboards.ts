import { apiRequest } from "./api";
import type { DashboardDesignSpec, ResearchChart } from "./research";

export interface DashboardFilter {
  column: string;
  options: Array<string | number | boolean>;
}

export interface DashboardKpi {
  key: string;
  label: string;
  value: number;
}

export interface DashboardSnapshot {
  schema_version: number;
  title: string;
  question: string;
  description: string;
  kpis: DashboardKpi[];
  charts: ResearchChart[];
  filters: DashboardFilter[];
  group_by: string[];
  analytics_rows: Array<Record<string, string | number | boolean | null>>;
  analytics_columns: string[];
  analytics_summary: Record<string, unknown>;
  report: string;
  design_spec: DashboardDesignSpec | null;
  visualization_warnings: string[];
}

export interface SavedDashboardSummary {
  id: string;
  title: string;
  question: string;
  source_job_id: string | null;
  chart_count: number;
  created_at: string;
  updated_at: string;
}

export interface SavedDashboard extends SavedDashboardSummary {
  snapshot: DashboardSnapshot;
}

export const dashboardsApi = {
  list: () => apiRequest<SavedDashboardSummary[]>("/dashboards"),
  get: (dashboardId: string) =>
    apiRequest<SavedDashboard>(`/dashboards/${encodeURIComponent(dashboardId)}`),
  create: (jobId: string, title?: string) =>
    apiRequest<SavedDashboard>("/dashboards", {
      method: "POST",
      body: { job_id: jobId, ...(title?.trim() ? { title: title.trim() } : {}) },
    }),
  rename: (dashboardId: string, title: string) =>
    apiRequest<SavedDashboard>(`/dashboards/${encodeURIComponent(dashboardId)}`, {
      method: "PATCH",
      body: { title },
    }),
  delete: (dashboardId: string) =>
    apiRequest<void>(`/dashboards/${encodeURIComponent(dashboardId)}`, {
      method: "DELETE",
    }),
};
