import "./UploadedDatasetAnalyticsPanel.css";
import type {
  DatasetAnalyticsPlan,
  UploadedDatasetAnalytics,
} from "../../services/research";

interface UploadedDatasetAnalyticsPanelProps {
  analytics?: UploadedDatasetAnalytics | null;
  plan?: DatasetAnalyticsPlan | null;
  status?: string | null;
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return String(value);
}

function formatOperation(
  operation: string,
  column?: string | null,
): string {
  if (operation === "count") return "Count rows";
  if (operation === "distinct_count") return `Distinct count of ${column ?? "values"}`;
  if (operation === "average") return `Average of ${column ?? "values"}`;
  if (operation === "sum") return `Sum of ${column ?? "values"}`;
  if (operation === "min") return `Minimum ${column ?? "value"}`;
  if (operation === "max") return `Maximum ${column ?? "value"}`;
  return `${operation} ${column ?? ""}`.trim();
}

export function UploadedDatasetAnalyticsPanel({
  analytics,
  plan,
  status,
}: UploadedDatasetAnalyticsPanelProps) {
  if (!analytics) return null;

  const resultColumns = analytics.results.length > 0
    ? Object.keys(analytics.results[0])
    : [];

  return (
    <section className="uploaded-analytics">
      <div className="uploaded-analytics-header">
        <div>
          <span className="uploaded-analytics-eyebrow">
            USER-UPLOADED DATASET
          </span>
          <h3>Dataset analytics</h3>
        </div>

        <span className="uploaded-analytics-status">
          {status || analytics.status || "Completed"}
        </span>
      </div>

      <div className="uploaded-analytics-metrics">
        <div>
          <span>Source rows</span>
          <strong>{analytics.source_rows.toLocaleString()}</strong>
        </div>
        <div>
          <span>Matched rows</span>
          <strong>{analytics.matched_rows.toLocaleString()}</strong>
        </div>
        <div>
          <span>Groups found</span>
          <strong>{analytics.group_count.toLocaleString()}</strong>
        </div>
        <div>
          <span>Groups returned</span>
          <strong>{analytics.returned_group_count.toLocaleString()}</strong>
        </div>
      </div>

      {plan && (
        <div className="uploaded-analytics-details">
          {plan.rationale && (
            <p className="uploaded-analytics-rationale">
              {plan.rationale}
            </p>
          )}

          {plan.group_by.length > 0 && (
            <div className="uploaded-analytics-detail">
              <strong>Grouped by</strong>
              <span>{plan.group_by.join(", ")}</span>
            </div>
          )}

          {plan.aggregations.length > 0 && (
            <div className="uploaded-analytics-detail">
              <strong>Metrics</strong>
              <span>
                {plan.aggregations
                  .map((item) => formatOperation(item.operation, item.column))
                  .join(" · ")}
              </span>
            </div>
          )}

          {plan.filters.length > 0 && (
            <div className="uploaded-analytics-detail">
              <strong>Filters</strong>
              <ul>
                {plan.filters.map((filter, index) => (
                  <li key={`${filter.column}-${index}`}>
                    {filter.column} {filter.operator.replaceAll("_", " ")}
                    {filter.value !== undefined
                      ? ` ${Array.isArray(filter.value) ? filter.value.join(", ") : formatValue(filter.value)}`
                      : ""}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {resultColumns.length > 0 ? (
        <div className="uploaded-analytics-table-wrapper">
          <table className="uploaded-analytics-table">
            <thead>
              <tr>
                {resultColumns.map((column) => (
                  <th key={column}>{column}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {analytics.results.map((result, index) => (
                <tr key={index}>
                  {resultColumns.map((column) => (
                    <td key={column}>{formatValue(result[column])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="uploaded-analytics-empty">
          No result rows were returned for this analysis.
        </p>
      )}

      {analytics.truncated && (
        <p className="uploaded-analytics-notice">
          Results were limited to the first {analytics.limit} groups.
          The dataset may contain additional matching groups.
        </p>
      )}

      {analytics.limitations.length > 0 && (
        <div className="uploaded-analytics-limitations">
          <strong>Analysis limitations</strong>
          <ul>
            {analytics.limitations.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
