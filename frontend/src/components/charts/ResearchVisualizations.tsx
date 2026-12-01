import type { CSSProperties } from "react";

import type {
  DashboardDesignSpec,
  ResearchVisualizations as ResearchVisualizationsData,
} from "../../services/research";
import ResearchChart from "./ResearchChart";
import { getReportCharts } from "./reportDataGuard";
import "./ResearchChart.css";

interface ResearchVisualizationsProps {
  visualizations?: ResearchVisualizationsData | null;
  designSpec?: DashboardDesignSpec | null;
  selectedDatasetId?: string | null;
}

type ReferenceDesignStyles = CSSProperties & {
  [key: `--${string}`]: string | number | undefined;
};

function safeColor(value: string | null | undefined, fallback: string): string {
  if (!value) return fallback;

  const candidate = value.trim();

  const isHex = /^#(?:[\da-f]{3}|[\da-f]{4}|[\da-f]{6}|[\da-f]{8})$/i.test(
    candidate,
  );

  const isRgb =
    /^rgba?\([\d.%\s,/]+\)$/i.test(candidate);

  const isHsl =
    /^hsla?\([\d.%\s,/]+\)$/i.test(candidate);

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

function buildReferenceStyles(
  spec: DashboardDesignSpec,
): ReferenceDesignStyles {
  const { layout, palette, typography } = spec;

  const gridColumns =
    layout.grid_columns === null
      ? 1
      : layout.grid_columns >= 12
        ? 3
        : layout.grid_columns >= 6
          ? 2
          : 1;

  const radius =
    layout.corner_style === "sharp"
      ? "2px"
      : layout.corner_style === "slightly_rounded"
        ? "6px"
        : layout.corner_style === "rounded"
          ? "13px"
          : layout.corner_style === "pill"
            ? "24px"
            : "10px";

  const spacing =
    layout.density === "compact"
      ? "10px"
      : layout.density === "spacious"
        ? "22px"
        : "15px";

  const cardPadding =
    layout.spacing_scale === "tight"
      ? "9px"
      : layout.spacing_scale === "generous"
        ? "21px"
        : "15px";

  const shadow =
    layout.card_style === "flat" || layout.card_style === "outlined"
      ? "none"
      : layout.card_style === "glass"
        ? "0 8px 24px rgb(0 0 0 / 10%)"
        : "0 3px 15px rgb(0 0 0 / 6%)";

  return {
    "--reference-primary": safeColor(palette.primary, "#4F46E5"),
    "--reference-secondary": safeColor(palette.secondary, "#0D9488"),
    "--reference-accent": safeColor(palette.accent, "#E59A35"),
    "--reference-background": safeColor(
      palette.background,
      "transparent",
    ),
    "--reference-surface": safeColor(palette.surface, "#FFFFFF"),
    "--reference-text": safeColor(palette.text, "#332E43"),
    "--reference-muted-text": safeColor(
      palette.muted_text,
      "#817B91",
    ),
    "--reference-border": safeColor(palette.border, "#EBE8F1"),
    "--reference-heading-font": safeFontFamily(
      typography.heading_font_family,
      "Inter, sans-serif",
    ),
    "--reference-body-font": safeFontFamily(
      typography.body_font_family,
      "Inter, sans-serif",
    ),
    "--reference-radius": radius,
    "--reference-gap": spacing,
    "--reference-card-padding": cardPadding,
    "--reference-card-shadow": shadow,
    "--reference-grid-columns": gridColumns,
  };
}

export function ResearchVisualizationsPanel({
  visualizations,
  designSpec,
  selectedDatasetId,
}: ResearchVisualizationsProps) {
  const sourceCharts = visualizations?.charts ?? [];
  const charts = getReportCharts(visualizations, selectedDatasetId);
  const warnings = [...(visualizations?.warnings ?? [])];
  if (selectedDatasetId && sourceCharts.length > 0 && charts.length < sourceCharts.length) {
    warnings.push("Charts without verified provenance for the selected dataset were hidden.");
  }

  if (charts.length === 0 && warnings.length === 0 && !designSpec) {
    return null;
  }

  const referenceStyles = designSpec
    ? buildReferenceStyles(designSpec)
    : undefined;

  return (
    <section
      className="research-visualizations"
      aria-label="Interactive research visualizations"
      data-reference-design={designSpec ? "true" : "false"}
      style={referenceStyles}
    >
      {charts.length > 0 && (
        <>
          <div className="research-visualizations-heading">
            <div>
              <h2>Interactive visualizations</h2>
              <p>
                {designSpec
                  ? "Chart styling is adapted from your visual reference; titles, metrics and labels are generated from your data."
                  : "Explore the analytical findings through interactive charts."}
              </p>
            </div>

            <span>
              {charts.length} {charts.length === 1 ? "CHART" : "CHARTS"}
            </span>
          </div>

          <div className="research-visualizations-grid">
            {charts.map((chart) => (
              <ResearchChart
                key={chart.id}
                chart={chart}
                designSpec={designSpec}
              />
            ))}
          </div>
        </>
      )}

      {warnings.length > 0 && (
        <div className="research-visualization-warnings" role="status">
          <strong>Visualization notes</strong>

          <ul>
            {warnings.map((warning, index) => (
              <li key={`${index}-${warning}`}>{warning}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}