import { API_BASE_URL, apiRequest } from "./api";

export interface ResearchRequest {
  question: string;
  conversation_id?: string;
  dataset_id?: string | null;
  reference_image_ids?: string[];
  model_provider?: "groq" | "ollama" | "openai";
  model_id?: string;
  requested_sources?: ("internal" | "external")[];
  start_date?: string | null;
  end_date?: string | null;
  fred_series_ids?: string[];
  news_query?: string | null;
  max_articles?: number;
  product_limit?: number;
}

export interface ResearchJobAccepted {
  job_id: string;
  conversation_id: string;
  status: "queued";
  status_url: string;
  events_url: string;
}

export interface ResearchJobCancellationResponse {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  cancellation_requested: boolean;
}

export interface ResearchJobCancellationResponse {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  cancellation_requested: boolean;
}

export interface ChartDataPoint {
  x: string;
  y: number | null;
  metadata: Record<
    string,
    string | number | boolean | null
  >;
}

export interface ChartSeries {
  name: string;
  render_as: "line" | "bar" | "scatter" | null;
  data: ChartDataPoint[];
}

export interface ResearchChart {
  id: string;
  title: string;
  description: string | null;
  chart_type: "line" | "bar";
  x_axis_title: string;
  y_axis_title: string;
  series: ChartSeries[];
}

export interface ResearchVisualizations {
  schema_version: 1;
  charts: ResearchChart[];
  warnings: string[];
}

export type DatasetAnalyticsValue =
  | string
  | number
  | boolean
  | null;

export type DatasetAnalyticsFilterOperator =
  | "eq"
  | "ne"
  | "gt"
  | "gte"
  | "lt"
  | "lte"
  | "contains"
  | "not_contains"
  | "in"
  | "not_in"
  | "between"
  | "is_null"
  | "is_not_null";

export interface DatasetAnalyticsFilter {
  column: string;
  operator: DatasetAnalyticsFilterOperator;
  value?: DatasetAnalyticsValue | DatasetAnalyticsValue[];
}

export interface DatasetAnalyticsAggregation {
  name: string;
  operation:
    | "count"
    | "sum"
    | "average"
    | "min"
    | "max"
    | "distinct_count";
  column?: string | null;
}

export interface DatasetAnalyticsSort {
  field: string;
  direction: "asc" | "desc";
}

export interface DatasetAnalyticsPlan {
  filters: DatasetAnalyticsFilter[];
  group_by: string[];
  aggregations: DatasetAnalyticsAggregation[];
  sort_by: DatasetAnalyticsSort[];
  limit: number;
  rationale?: string;
}

export interface UploadedDatasetAnalytics {
  status: string;
  source_rows: number;
  matched_rows: number;
  group_count: number;
  returned_group_count: number;
  limit: number;
  truncated: boolean;
  group_by: string[];
  aggregations: DatasetAnalyticsAggregation[];
  filters: DatasetAnalyticsFilter[];
  sort_by: DatasetAnalyticsSort[];
  results: Array<Record<string, DatasetAnalyticsValue>>;
  limitations: string[];
}

export interface DashboardColorPalette {
  primary: string | null;
  secondary: string | null;
  accent: string | null;
  background: string | null;
  surface: string | null;
  text: string | null;
  muted_text: string | null;
  border: string | null;
  positive: string | null;
  negative: string | null;
  warning: string | null;
  dominant_colors: string[];
}

export interface DashboardTypography {
  heading_font_family: string | null;
  body_font_family: string | null;
  heading_weight: string | null;
  body_weight: string | null;
  heading_scale: string | null;
  body_scale: string | null;
  hierarchy_notes: string[];
}

export interface DashboardLayout {
  canvas_type: "dashboard" | "analytics_application" | "report" | "unknown";
  orientation: "landscape" | "portrait" | "mixed" | "unknown";
  density: "compact" | "balanced" | "spacious" | "unknown";
  grid_columns: number | null;
  has_sidebar: boolean | null;
  sidebar_position: "left" | "right" | "none" | "unknown";
  header_style: "fixed" | "sticky" | "static" | "minimal" | "unknown";
  navigation_style: "sidebar" | "top" | "tabs" | "none" | "unknown";
  content_alignment: "left" | "centered" | "full_width" | "mixed" | "unknown";
  spacing_scale: "tight" | "moderate" | "generous" | "unknown";
  card_style: "flat" | "outlined" | "elevated" | "glass" | "mixed" | "unknown";
  corner_style:
    | "sharp"
    | "slightly_rounded"
    | "rounded"
    | "pill"
    | "mixed"
    | "unknown";
  visual_hierarchy: string | null;
}

export interface DashboardComponent {
  kind:
    | "header"
    | "navigation"
    | "kpi_group"
    | "chart"
    | "table"
    | "filter"
    | "text"
    | "summary"
    | "other";
  content_role: string;
  placement: string | null;
  relative_width: number | null;
  relative_height: number | null;
  emphasis: "low" | "medium" | "high";
  chart_form:
    | "line"
    | "bar"
    | "area"
    | "donut"
    | "pie"
    | "scatter"
    | "mixed"
    | "other"
    | null;
  visual_notes: string | null;
}

export interface DashboardResponsiveBehavior {
  desktop: string | null;
  tablet: string | null;
  mobile: string | null;
  mobile_navigation:
    | "collapsed_sidebar"
    | "bottom_navigation"
    | "top_navigation"
    | "none"
    | "unknown";
  card_stacking: string | null;
}

export interface DashboardDesignSpec {
  schema_version: 1;
  design_summary: string;
  layout: DashboardLayout;
  palette: DashboardColorPalette;
  typography: DashboardTypography;
  components: DashboardComponent[];
  styling_guidelines: string[];
  responsive: DashboardResponsiveBehavior;
  confidence: number;
}

export interface ResearchJobResult {
  report?: string;
  analyst_findings?: unknown;
  collector_findings?: unknown;
  evidence_grade?: unknown;
  quantitative_analysis?: unknown;
  uploaded_dataset_analytics_plan?: DatasetAnalyticsPlan | null;
  uploaded_dataset_analytics?: UploadedDatasetAnalytics | null;
  uploaded_dataset_analytics_status?: string | null;
  visualizations?: ResearchVisualizations | null;
  dashboard_design_spec?: DashboardDesignSpec | null;
  errors?: string[];
}

export interface ResearchJobResponse {
  job_id: string;
  question: string;
  status: | "queued" | "running" | "completed" | "failed" | "cancelled";
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  result: ResearchJobResult | null;
  error: string | null;
}

export interface ResearchConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  job_count: number;
  last_message_at: string | null;
}

export interface ResearchConversationDetail
  extends ResearchConversationSummary {
  jobs: ResearchJobResponse[];
}

export interface ResearchEventPayload {
  message?: string;
  stage?: string;
  status?: string;
}

export interface ResearchJobCancellationResponse {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  cancellation_requested: boolean;
}

export const researchApi = {
  submit: (payload: ResearchRequest) =>
    apiRequest<ResearchJobAccepted>("/research/jobs", {
      method: "POST",
      body: payload,
    }),

  reviseJob: (jobId: string, question: string) =>
    apiRequest<ResearchJobAccepted>(
      `/research/jobs/${encodeURIComponent(jobId)}/revise`,
      {
        method: "POST",
        body: { question },
      },
    ),


  cancelJob: (jobId: string) =>
    apiRequest<ResearchJobCancellationResponse>(
      `/research/jobs/${encodeURIComponent(jobId)}/cancel`,
      {
        method: "POST",
      },
    ),

  getJob: (jobId: string) =>
    apiRequest<ResearchJobResponse>(
      `/research/jobs/${encodeURIComponent(jobId)}`,
    ),

  listConversations: () =>
    apiRequest<ResearchConversationSummary[]>("/conversations"),

  getConversation: (conversationId: string) =>
    apiRequest<ResearchConversationDetail>(
      `/conversations/${encodeURIComponent(conversationId)}`,
    ),

  renameConversation: (conversationId: string, title: string) =>
    apiRequest<ResearchConversationSummary>(
      `/conversations/${encodeURIComponent(conversationId)}`,
      {
        method: "PATCH",
        body: { title },
      },
    ),

  deleteConversation: (conversationId: string) =>
    apiRequest<void>(
      `/conversations/${encodeURIComponent(conversationId)}`,
      { method: "DELETE" },
    ),

  // The API returns an events URL for newly accepted jobs. Resolve it against
  // the API base while preserving the existing API prefix.
  eventsUrl: (eventsUrl: string) =>
    new URL(eventsUrl, API_BASE_URL).toString(),

  // Conversation history stores the job ID, not its original events URL.
  // Rebuild the same endpoint when reconnecting to an active historical job.
  jobEventsUrl: (jobId: string) =>
    `${API_BASE_URL}/research/jobs/${encodeURIComponent(jobId)}/events`,
};
