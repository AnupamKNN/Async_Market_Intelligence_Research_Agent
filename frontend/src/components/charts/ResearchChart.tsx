import { lazy, Suspense, useMemo } from "react";
import type { PlotParams } from "react-plotly.js";

import type {
  DashboardDesignSpec,
  ResearchChart as ResearchChartSpec,
  ChartDataPoint,
} from "../../services/research";
import "./ResearchChart.css";
import {
  getDashboardColorway,
  referenceDashboardTheme,
  resolveDashboardPalette,
  withReferencePlotTheme,
} from "./dashboardReferenceTheme";

// Plotly is loaded only when a chart is rendered.
const Plot = lazy(() => import("./PlotlyRenderer"));

const SERIES_COLORS = [
  "#4F46E5",
  "#0D9488",
  "#E59A35",
  "#D66A85",
  "#4385C5",
];

const TOP_PRODUCT_COLORS = [
  "#4F46E5",
  "#0D9488",
  "#E59A35",
  "#D66A85",
  "#4385C5",
  "#7C5AC7",
  "#299D8F",
  "#C47745",
  "#477DB5",
  "#A65D91",
];

const SEASONALITY_COLORS = [
  "#4F46E5",
  "#0D9488",
  "#E59A35",
  "#D66A85",
  "#4385C5",
  "#8B6CC7",
  "#299D8F",
  "#CB8450",
  "#5276B8",
  "#B45E82",
  "#6C9B65",
  "#A18BCA",
];

function safeThemeColor(
  value: string | null | undefined,
  fallback: string,
): string {
  if (!value) return fallback;

  const candidate = value.trim();
  const isHex = /^#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(candidate);
  const isRgb = /^rgba?\([\d.%\s,/]+\)$/i.test(candidate);
  const isHsl = /^hsla?\([\d.%\s,/]+\)$/i.test(candidate);

  return isHex || isRgb || isHsl ? candidate : fallback;
}

function safeFontFamily(
  value: string | null | undefined,
  fallback: string,
): string {
  if (!value || !/^[a-zA-Z0-9 ,'"-]{1,100}$/.test(value.trim())) {
    return fallback;
  }

  return value.trim();
}

function getSeriesColors(
  designSpec?: DashboardDesignSpec | null,
  themeVariant: "report" | "dashboard" = "report",
): string[] {
  if (themeVariant === "dashboard") {
    return getDashboardColorway(designSpec);
  }

  if (!designSpec) {
    return SERIES_COLORS;
  }

  const dominantColors = designSpec.palette.dominant_colors
    .map((value) => safeThemeColor(value, ""))
    .filter((value) => value.length > 0);

  if (dominantColors.length > 0) {
    return dominantColors;
  }

  return [
    safeThemeColor(designSpec.palette.primary, SERIES_COLORS[0]),
    safeThemeColor(designSpec.palette.secondary, SERIES_COLORS[1]),
    safeThemeColor(designSpec.palette.accent, SERIES_COLORS[2]),
  ];
}

function getBarColors(
  chartId: string,
  series: ResearchChartSpec["series"][number],
  fallbackColor: string,
  designSpec?: DashboardDesignSpec | null,
  themeVariant: "report" | "dashboard" = "report",
): string | string[] {
  const designColors = getSeriesColors(designSpec, themeVariant);
  const resolvedPalette = themeVariant === "dashboard"
    ? resolveDashboardPalette(designSpec)
    : null;

  switch (chartId) {
    case "top-products":
      return series.data.map((_, index) =>
        designSpec || themeVariant === "dashboard"
          ? designColors[index % designColors.length]
          : TOP_PRODUCT_COLORS[index % TOP_PRODUCT_COLORS.length],
      );

    case "sales-seasonality":
      return series.data.map((_, index) =>
        designSpec || themeVariant === "dashboard"
          ? designColors[index % designColors.length]
          : SEASONALITY_COLORS[index % SEASONALITY_COLORS.length],
      );

    case "monthly-sales-anomalies":
      return series.data.map((point) => {
        if (point.metadata.direction === "high") {
          return safeThemeColor(
            designSpec?.palette.negative,
            resolvedPalette?.danger ?? "#E05252",
          );
        }

        if (point.metadata.direction === "low") {
          return safeThemeColor(
            designSpec?.palette.warning,
            resolvedPalette?.warning ?? "#4385C5",
          );
        }

        return safeThemeColor(
          designSpec?.palette.muted_text,
          resolvedPalette?.muted ?? "#9295A5",
        );
      });

    default:
      return fallbackColor;
  }
}

function escapePlotlyText(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatMetadataLabel(value: string): string {
  return escapePlotlyText(
    value
      .replace(/_/g, " ")
      .replace(/([a-z])([A-Z])/g, "$1 $2"),
  );
}

interface ResearchChartProps {
  chart: ResearchChartSpec;
  designSpec?: DashboardDesignSpec | null;
  onPointSelect?: (point: ChartDataPoint) => void;
  themeVariant?: "report" | "dashboard";
}

export default function ResearchChart({
  chart,
  designSpec,
  onPointSelect,
  themeVariant = "report",
}: ResearchChartProps) {
  const isHorizontalBar = chart.chart_type === "bar";

  const hasValues = chart.series.some((series) =>
    series.data.some((point) => point.y !== null),
  );

  const plotData = useMemo<PlotParams["data"]>(() => {
    const traces: PlotParams["data"] = [];

    chart.series.forEach((series, seriesIndex) => {
      const renderAs = series.render_as ?? chart.chart_type;
      const seriesColors = getSeriesColors(designSpec, themeVariant);
      const color = seriesColors[seriesIndex % seriesColors.length];

      const metadataKeys = Array.from(
        new Set(
          series.data.flatMap((point) =>
            Object.keys(point.metadata),
          ),
        ),
      );

      const customdata = series.data.map((point) =>
        metadataKeys.map((key) => {
          const value = point.metadata[key] ?? "—";

          return typeof value === "string"
            ? escapePlotlyText(value)
            : value;
        }),
      );

      const metadataHoverTemplate = metadataKeys
        .map(
          (key, index) =>
            `<br>${formatMetadataLabel(key)}: %{customdata[${index}]}`,
        )
        .join("");

      const hovertemplate = isHorizontalBar
        ? `%{y}<br><b>%{fullData.name}</b>: %{x}${metadataHoverTemplate}<extra></extra>`
        : `%{x}<br><b>%{fullData.name}</b>: %{y}${metadataHoverTemplate}<extra></extra>`;

      if (renderAs === "bar") {
        traces.push({
          type: "bar",
          orientation: "h",
          name: series.name,
          x: series.data.map((point) => point.y),
          y: series.data.map((point) => point.x),
          customdata,
          marker: {
            color: getBarColors(chart.id, series, color, designSpec, themeVariant),
            line: {
              color: themeVariant === "dashboard"
                ? resolveDashboardPalette(designSpec).text
                : "rgba(255,255,255,0.85)",
              width: themeVariant === "dashboard" ? 0.55 : 1,
            },
          },
          hovertemplate,
        });
        return;
      }

      traces.push({
        type: "scatter",
        mode: renderAs === "scatter" ? "markers" : "lines+markers",
        name: series.name,
        x: series.data.map((point) => point.x),
        y: series.data.map((point) => point.y),
        customdata,
        connectgaps: false,
        line: {
          color,
          width: 2.5,
          shape: "linear",
        },
        marker: {
          color,
          size: 7,
        },
        hovertemplate,
      });
    });

    return traces;
  }, [chart, isHorizontalBar, designSpec, themeVariant]);

  const layout = useMemo<NonNullable<PlotParams["layout"]>>(
    () => {
      const palette = designSpec?.palette;
      const resolvedPalette = themeVariant === "dashboard"
        ? resolveDashboardPalette(designSpec)
        : null;

      const textColor = themeVariant === "dashboard"
        ? resolvedPalette?.text ?? referenceDashboardTheme.text
        : safeThemeColor(palette?.text, "#625d70");
      const mutedTextColor = themeVariant === "dashboard"
        ? resolvedPalette?.muted ?? referenceDashboardTheme.muted
        : safeThemeColor(palette?.muted_text, textColor);
      const borderColor = themeVariant === "dashboard"
        ? resolvedPalette?.border ?? referenceDashboardTheme.grid
        : safeThemeColor(palette?.border, "#ece9f2");
      const fontFamily = safeFontFamily(
        designSpec?.typography.body_font_family,
        "Inter, sans-serif",
      );

      const baseLayout: NonNullable<PlotParams["layout"]> = {
        autosize: true,
        height: 360,
        margin: {
          l: isHorizontalBar ? 175 : 62,
          r: 24,
          t: 20,
          b: isHorizontalBar ? 55 : 75,
        },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: {
          family: fontFamily,
          size: 10,
          color: textColor,
        },
        showlegend: chart.series.length > 1,
        legend: {
          orientation: "h",
          x: 0,
          y: -0.25,
          font: {
            size: 10,
            color: textColor,
          },
        },
        hovermode: "closest",
        bargap: 0.3,
        barmode: "group",
        xaxis: {
          title: {
            text: isHorizontalBar
              ? chart.y_axis_title
              : chart.x_axis_title,
            font: { color: textColor },
          },
          automargin: true,
          gridcolor: isHorizontalBar
            ? "rgba(0,0,0,0)"
            : borderColor,
          zerolinecolor: borderColor,
          tickfont: {
            size: 10,
            color: mutedTextColor,
          },
        },
        yaxis: {
          title: {
            text: isHorizontalBar
              ? chart.x_axis_title
              : chart.y_axis_title,
            font: { color: textColor },
          },
          automargin: true,
          autorange: isHorizontalBar ? "reversed" : undefined,
          gridcolor: isHorizontalBar
            ? "rgba(0,0,0,0)"
            : borderColor,
          zerolinecolor: borderColor,
          tickfont: {
            size: 10,
            color: mutedTextColor,
          },
        },
      };

      if (themeVariant !== "dashboard") return baseLayout;

      return withReferencePlotTheme(
        baseLayout as unknown as Record<string, unknown>,
        {
          text: textColor,
          muted: mutedTextColor,
          grid: borderColor,
          colorway: getSeriesColors(designSpec, themeVariant),
          surfaceHighlight: resolvedPalette?.surfaceHighlight ?? referenceDashboardTheme.surfaceHighlight,
          accent: resolvedPalette?.primary ?? referenceDashboardTheme.accent,
        },
      ) as NonNullable<PlotParams["layout"]>;
    },
    [chart, isHorizontalBar, designSpec, themeVariant],
  );

  const config = useMemo<NonNullable<PlotParams["config"]>>(
    () => ({
      responsive: true,
      displaylogo: false,
      displayModeBar: "hover",
      scrollZoom: false,
      toImageButtonOptions: {
        format: "png",
        filename: `research-chart-${chart.id}`,
        scale: 2,
      },
    }),
    [chart.id],
  );

  const handlePlotClick: NonNullable<PlotParams["onClick"]> = (event) => {
    if (!onPointSelect) return;
    const selected = event.points?.[0];
    if (!selected) return;
    const point = chart.series[selected.curveNumber]?.data[selected.pointNumber];
    if (point) onPointSelect(point);
  };

  return (
    <article
      className="research-chart-card"
      data-reference-design={designSpec ? "true" : undefined}
    >
      <div className="research-chart-heading">
        <div>
          <h3>{chart.title}</h3>
          {chart.description && <p>{chart.description}</p>}
        </div>
      </div>

      {!hasValues ? (
        <div className="research-chart-empty" role="status">
          No plottable data points are available for this chart.
        </div>
      ) : (
        <div className="research-chart-plot">
          <Suspense
            fallback={
              <div className="research-chart-loading" role="status">
                Loading interactive chart...
              </div>
            }
          >
            <Plot
              data={plotData}
              layout={layout}
              config={config}
              onClick={onPointSelect ? handlePlotClick : undefined}
              useResizeHandler
              style={{
                width: "100%",
                height: "100%",
              }}
            />
          </Suspense>
        </div>
      )}
    </article>
  );
}