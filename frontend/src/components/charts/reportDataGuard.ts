import type { ResearchChart } from "../../services/research";

/**
 * Frontend defence-in-depth for report charts.
 * The backend is responsible for source selection and data validation;
 * this guard prevents a chart without matching dataset provenance from being
 * displayed alongside a selected uploaded dataset.
 */
export function chartsForSelectedDataset(
  charts: ResearchChart[] | undefined,
  selectedDatasetId?: string | null,
): ResearchChart[] {
  if (!Array.isArray(charts)) return [];

  // No uploaded dataset was selected: preserve the normal internal-research
  // visualization path and historical charts.
  if (!selectedDatasetId) return charts;

  return charts.filter((chart) => {
    if (
      chart?.source?.kind !== "uploaded_dataset" ||
      chart.source.dataset_id !== selectedDatasetId ||
      !Array.isArray(chart.series) ||
      chart.series.length === 0
    ) {
      return false;
    }

    return chart.series.every((series) =>
      Array.isArray(series.data) &&
      series.data.every((point) =>
        typeof point.x === "string" &&
        (point.y === null || (typeof point.y === "number" && Number.isFinite(point.y))),
      ),
    );
  });
}

export function getReportCharts(
  visualizations: { charts?: ResearchChart[] } | null | undefined,
  selectedDatasetId?: string | null,
): ResearchChart[] {
  return chartsForSelectedDataset(visualizations?.charts, selectedDatasetId);
}
