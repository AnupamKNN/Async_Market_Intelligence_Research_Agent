import { useMemo, useState, type CSSProperties } from "react";
import {
  BarChart3,
  CalendarDays,
  Database,
  Download,
  FileText,
  Filter,
  Home,
  LayoutDashboard,
  RefreshCw,
  Settings,
} from "lucide-react";

import ResearchChart from "./ResearchChart";
import type { ChartDataPoint, DashboardDesignSpec } from "../../services/research";
import type { DashboardSnapshot } from "../../services/dashboards";
import {
  designSpecToCssVariables,
  getDashboardColorway,
} from "./dashboardReferenceTheme";
import "./DashboardResultPanel.css";
import "./dashboard-reference-theme.css";

interface DashboardResultPanelProps {
  snapshot: DashboardSnapshot;
  saving?: boolean;
  saveError?: string;
  hideHeading?: boolean;
  onSave?: () => void;
}

type ThemeStyle = CSSProperties & { [key: `--${string}`]: string | undefined };

function formatKpi(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2, notation: Math.abs(value) >= 1_000_000 ? "compact" : "standard" }).format(value);
}

function safeFontFamily(value: string | null | undefined, fallback: string): string {
  if (!value || !/^[a-zA-Z0-9 ,_'"-]{1,100}$/.test(value.trim())) return fallback;
  return value.trim();
}

function safeFontWeight(value: string | null | undefined, fallback: string): string {
  if (!value) return fallback;
  const candidate = value.trim().toLowerCase();
  return /^(100|200|300|400|500|600|700|800|900|normal|bold|bolder|lighter)$/.test(candidate)
    ? candidate
    : fallback;
}

function formatMetric(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    maximumFractionDigits: 1,
    notation: Math.abs(value) >= 100_000 ? "compact" : "standard",
  }).format(value);
}

function Sparkline({ values, color }: { values: number[]; color: string }) {
  const finite = values.filter(Number.isFinite);
  if (finite.length < 2) return <span className="dashboard-result-sparkline-empty" />;
  const width = 112;
  const height = 30;
  const padding = 3;
  const min = Math.min(...finite);
  const max = Math.max(...finite);
  const range = max - min || 1;
  const points = finite.map((value, index) => {
    const x = padding + (index / (finite.length - 1)) * (width - padding * 2);
    const y = height - padding - ((value - min) / range) * (height - padding * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  return (
    <svg className="dashboard-result-sparkline" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <polyline points={points} fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function buildTheme(spec: DashboardDesignSpec | null): ThemeStyle {
  return {
    ...designSpecToCssVariables(spec),
    "--db-heading-font": safeFontFamily(spec?.typography.heading_font_family, "Inter, sans-serif"),
    "--db-body-font": safeFontFamily(spec?.typography.body_font_family, "Inter, sans-serif"),
    "--db-heading-weight": safeFontWeight(spec?.typography.heading_weight, "700"),
    "--db-body-weight": safeFontWeight(spec?.typography.body_weight, "400"),
  };
}

export default function DashboardResultPanel({ snapshot, saving = false, saveError = "", hideHeading = false, onSave }: DashboardResultPanelProps) {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const rows = useMemo(
    () => snapshot.analytics_rows.filter((row) => Object.entries(filters).every(([column, value]) => !value || String(row[column] ?? "") === value)),
    [snapshot.analytics_rows, filters],
  );
  const charts = useMemo(() => snapshot.charts.map((chart) => ({
    ...chart,
    series: chart.series.map((series) => ({
      ...series,
      data: series.data.filter((point) => Object.entries(filters).every(([column, value]) => {
        if (!value || !Object.prototype.hasOwnProperty.call(point.metadata, column)) return true;
        return String(point.metadata[column] ?? "") === value;
      })),
    })),
  })), [snapshot.charts, filters]);

  const selectPoint = (point: ChartDataPoint) => {
    const selected: Record<string, string> = {};
    for (const column of snapshot.group_by) {
      const value = point.metadata[column];
      if (value !== null && value !== undefined) selected[column] = String(value);
    }
    if (Object.keys(selected).length) setFilters((current) => ({ ...current, ...selected }));
  };

  const designSpec = snapshot.design_spec;
  const theme = buildTheme(designSpec);
  const kpis = snapshot.kpis.slice(0, 6);
  const ringColors = getDashboardColorway(designSpec);
  const primaryRingColor = ringColors[0] ?? theme["--db-primary"] ?? "#777bff";
  const secondaryRingColor = ringColors[1] ?? ringColors[0] ?? primaryRingColor;
  const accentRingColor = ringColors[2] ?? ringColors[0] ?? primaryRingColor;
  const layout = designSpec?.layout;
  const hasReferenceSidebar = layout?.has_sidebar === true
    && layout.navigation_style === "sidebar"
    && layout.sidebar_position !== "none";
  const sidebarPosition = layout?.sidebar_position === "right" ? "right" : "left";
  const retailChartIds = ["top-products", "monthly-sales-trend", "monthly-growth-trends", "sales-seasonality", "monthly-sales-anomalies"];
  // Use the hand-arranged retail layout only when its full set of chart slots
  // exists. Partial chart sets should use the content-aware flexible layout.
  const isRetailLayout = retailChartIds.every((id) => charts.some((chart) => chart.id === id));
  const productChart = charts.find((chart) => chart.id === "top-products")
    ?? charts.find((chart) => chart.chart_type === "bar");
  const topProducts = (productChart?.series[0]?.data ?? []).slice(0, 3);
  const salesChart = charts.find((chart) => chart.id === "monthly-sales-trend")
    ?? charts.find((chart) => chart.chart_type === "line");
  const salesPoints = salesChart?.series[0]?.data ?? [];
  const salesValues = salesPoints.map((point) => point.y).filter((value): value is number => value !== null && Number.isFinite(value));
  const latestSalesPoint = [...salesPoints].reverse().find((point) => point.y !== null);
  const growthChart = charts.find((chart) => chart.id === "monthly-growth-trends");
  const growthSeries = growthChart?.series.find((series) => series.name.toLowerCase().includes("month-over-month")) ?? growthChart?.series[0];
  const growthPoints = growthSeries?.data ?? [];
  const growthValues = growthPoints.map((point) => point.y).filter((value): value is number => value !== null && Number.isFinite(value));
  const latestGrowth = [...growthPoints].reverse().find((point) => point.y !== null);
  const seasonalityChart = charts.find((chart) => chart.id === "sales-seasonality");
  const strongestSeason = [...(seasonalityChart?.series[0]?.data ?? [])].filter((point) => point.y !== null).sort((a, b) => (b.y ?? 0) - (a.y ?? 0))[0];
  const remainingKpis = kpis.slice(3);

  return (
    <section
      className="dashboard-result"
      style={theme}
      aria-label="Generated interactive dashboard"
      data-has-sidebar={hasReferenceSidebar ? "true" : "false"}
      data-sidebar-position={sidebarPosition}
      data-card-style={layout?.card_style ?? "unknown"}
      data-orientation={layout?.orientation ?? "unknown"}
      data-header-style={layout?.header_style ?? "unknown"}
      data-content-alignment={layout?.content_alignment ?? "unknown"}
    >
      {hasReferenceSidebar && (
        <aside className="dashboard-result-rail" aria-hidden="true">
          <span className="dashboard-result-rail-brand"><LayoutDashboard size={17} /></span>
          <span className="dashboard-result-rail-active"><Home size={16} /></span>
          <span><BarChart3 size={16} /></span>
          <span><Database size={16} /></span>
          <span><FileText size={16} /></span>
          <span className="dashboard-result-rail-spacer" />
          <span><Settings size={16} /></span>
        </aside>
      )}
      <header className="dashboard-result-topbar">
        <div className="dashboard-result-brand"><LayoutDashboard size={17} /><span>MarketLens AI BUSINESS INTELLIGENCE</span></div>
        <span className="dashboard-result-live"><span /> GENERATED DASHBOARD</span>
      </header>

      {saveError && <div className="dashboard-result-save-error" role="alert">{saveError}</div>}

      {!hideHeading && <div className="dashboard-result-titlebar">
        <div>
          <span className="dashboard-result-eyebrow">DATA-DRIVEN OVERVIEW</span>
          <h2>{snapshot.title}</h2>
          <p>{snapshot.description || "Interactive insights generated from your dataset."}</p>
        </div>
        <div className="dashboard-result-actions">
          <span className="dashboard-result-coverage"><CalendarDays size={13} /> Dataset insights</span>
          {onSave && (
            <button type="button" onClick={onSave} disabled={saving}>
              <Download size={14} /> {saving ? "Saving..." : "Save dashboard"}
            </button>
          )}
        </div>
      </div>}

      <div className="dashboard-result-overview">
        {kpis.length > 0 && (
          <section className="dashboard-result-kpi-panel" aria-label="Key performance indicators">
            <div className="dashboard-result-panel-heading">KEY PERFORMANCE INDICATORS</div>
            <div className="dashboard-result-kpis">
              {kpis.slice(0, 3).map((kpi, index) => (
                <article className="dashboard-result-kpi" key={kpi.key}>
                  <span className="dashboard-result-kpi-ring" style={{ "--kpi-color": ringColors[index % ringColors.length] } as CSSProperties}>
                    <strong>{formatKpi(kpi.value)}</strong>
                  </span>
                  <span className="dashboard-result-kpi-label">{kpi.label}</span>
                </article>
              ))}
            </div>
            {remainingKpis.length > 0 && (
              <div className="dashboard-result-secondary-kpis">
                {remainingKpis.map((kpi) => (
                  <div key={kpi.key}><span>{kpi.label}</span><strong>{formatKpi(kpi.value)}</strong></div>
                ))}
              </div>
            )}
          </section>
        )}

        {topProducts.length > 0 && (
          <section className="dashboard-result-top-items" aria-label="Leading products">
            <div className="dashboard-result-panel-heading">{productChart?.id === "top-products" ? "TOP PERFORMING PRODUCTS" : "TOP ANALYTICAL GROUPS"}</div>
            {topProducts.map((point, index) => {
              const maximum = Math.max(...topProducts.map((item) => Math.abs(item.y ?? 0)), 1);
              const value = point.y ?? 0;
              return (
                <div className="dashboard-result-top-item" key={`${point.x}-${index}`}>
                  <span className="dashboard-result-top-item-rank">{index + 1}</span>
                  <div className="dashboard-result-top-item-copy">
                    <strong title={point.x}>{point.x}</strong>
                    <span className="dashboard-result-top-item-track"><span style={{ width: `${Math.max(3, Math.abs(value) / maximum * 100)}%` }} /></span>
                  </div>
                  <strong className="dashboard-result-top-item-value">{formatMetric(value)}</strong>
                </div>
              );
            })}
          </section>
        )}

        {(salesPoints.length > 0 || growthPoints.length > 0 || strongestSeason) && (
          <section className="dashboard-result-trend-panel" aria-label="Performance trends">
            <div className="dashboard-result-panel-heading">PERFORMANCE TRENDS</div>
            {salesPoints.length > 0 && (
              <div className="dashboard-result-trend-row">
                <div><span>{salesChart?.id === "monthly-sales-trend" ? "Latest monthly sales" : "Latest trend value"}</span><strong>{formatMetric(latestSalesPoint?.y)}</strong><small>{latestSalesPoint?.x ?? "Latest period"}</small></div>
                <Sparkline values={salesValues.slice(-12)} color={theme["--db-primary"] ?? primaryRingColor} />
              </div>
            )}
            {growthPoints.length > 0 && (
              <div className="dashboard-result-trend-row">
                <div><span>Latest monthly growth</span><strong>{latestGrowth?.y === null || latestGrowth?.y === undefined ? "—" : `${formatMetric(latestGrowth.y)}%`}</strong><small>{latestGrowth?.x ?? "Latest period"}</small></div>
                <Sparkline values={growthValues.slice(-12)} color={theme["--db-secondary"] ?? secondaryRingColor} />
              </div>
            )}
            {strongestSeason && (
              <div className="dashboard-result-trend-row">
                <div><span>Strongest seasonal period</span><strong>{strongestSeason.x}</strong><small>{formatMetric(strongestSeason.y)} index</small></div>
                <span className="dashboard-result-season-mark" style={{ background: theme["--db-accent"] ?? accentRingColor }} />
              </div>
            )}
          </section>
        )}
      </div>

      {snapshot.filters.length > 0 && (
        <div className="dashboard-result-filterbar">
          <div className="dashboard-result-filter-label"><Filter size={15} /><strong>Explore your data</strong></div>
          {snapshot.filters.map((filter) => (
            <label key={filter.column}>
              <span>{filter.column.replaceAll("_", " ")}</span>
              <select value={filters[filter.column] ?? ""} onChange={(event) => setFilters((current) => ({ ...current, [filter.column]: event.target.value }))}>
                <option value="">All</option>
                {filter.options.map((option) => <option key={`${typeof option}-${String(option)}`} value={String(option)}>{String(option)}</option>)}
              </select>
            </label>
          ))}
          <button type="button" onClick={() => setFilters({})}><RefreshCw size={13} /> Reset</button>
        </div>
      )}

      <div className={`dashboard-result-grid ${isRetailLayout ? "dashboard-result-grid-retail" : ""}`}>
        {charts.map((chart) => (
          <div className="dashboard-result-chart" data-chart-id={chart.id} key={chart.id}>
            <ResearchChart chart={chart} designSpec={designSpec} onPointSelect={selectPoint} themeVariant="dashboard" />
          </div>
        ))}
      </div>

      {snapshot.analytics_columns.length > 0 && rows.length > 0 && (
        <details className="dashboard-result-data">
          <summary>View analytical data · {rows.length.toLocaleString()} groups</summary>
          <div className="dashboard-result-table-wrap">
            <table>
              <thead><tr>{snapshot.analytics_columns.map((column) => <th key={column}>{column.replaceAll("_", " ")}</th>)}</tr></thead>
              <tbody>{rows.slice(0, 100).map((row, index) => <tr key={index}>{snapshot.analytics_columns.map((column) => <td key={column}>{row[column] === null || row[column] === undefined ? "—" : String(row[column])}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </details>
      )}

      {snapshot.visualization_warnings.length > 0 && (
        <div className="dashboard-result-warnings">{snapshot.visualization_warnings.map((warning) => <p key={warning}>{warning}</p>)}</div>
      )}
    </section>
  );
}
