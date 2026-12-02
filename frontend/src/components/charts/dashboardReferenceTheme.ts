import type { CSSProperties } from "react";
import type { DashboardDesignSpec } from "../../services/research";

/** Static defaults are used only when a dashboard has no usable reference spec. */
export const referenceDashboardTheme = {
  canvas: "#111633",
  surface: "#1D2452",
  surfaceAlt: "#252E66",
  surfaceHighlight: "#303B7A",
  text: "#F3F5FF",
  muted: "#AAB2D8",
  accent: "#777BFF",
  accentCyan: "#6DDDE0",
  positive: "#54C8A2",
  warning: "#E8B75E",
  danger: "#F07189",
  grid: "#39416F",
  colorway: ["#777BFF", "#6DDDE0", "#54C8A2", "#E8B75E", "#F07189", "#A78BFA"],
} as const;

type PlotLayout = Record<string, unknown>;
type PlotTheme = {
  text: string;
  muted: string;
  grid: string;
  surfaceHighlight: string;
  accent: string;
  colorway: readonly string[] | string[];
};

export type ResolvedDashboardPalette = {
  canvas: string;
  surface: string;
  surfaceAlt: string;
  surfaceHighlight: string;
  text: string;
  muted: string;
  primary: string;
  secondary: string;
  accent: string;
  positive: string;
  warning: string;
  danger: string;
  border: string;
  colorway: string[];
};

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null
    ? value as Record<string, unknown>
    : {};
}

function safeColor(value: string | null | undefined): string | null {
  if (!value) return null;
  const candidate = value.trim();
  return /^#(?:[\da-f]{3}|[\da-f]{4}|[\da-f]{6}|[\da-f]{8})$/i.test(candidate)
    || /^rgba?\([\d.%\s,/]+\)$/i.test(candidate)
    || /^hsla?\([\d.%\s,/]+\)$/i.test(candidate)
    ? candidate
    : null;
}

function hexRgb(value: string): [number, number, number] | null {
  const match = /^#([\da-f]{6})$/i.exec(value);
  if (!match) return null;
  return [
    Number.parseInt(match[1].slice(0, 2), 16),
    Number.parseInt(match[1].slice(2, 4), 16),
    Number.parseInt(match[1].slice(4, 6), 16),
  ];
}

function relativeLuminance(value: string): number {
  const rgb = hexRgb(value);
  if (!rgb) return 0.5;
  const channels = rgb.map((channel) => {
    const normalized = channel / 255;
    return normalized <= 0.04045
      ? normalized / 12.92
      : ((normalized + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
}

function contrastRatio(first: string, second: string): number {
  const values = [relativeLuminance(first), relativeLuminance(second)].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

function colorDistance(first: string, second: string): number {
  const left = hexRgb(first);
  const right = hexRgb(second);
  if (!left || !right) return 255;
  return Math.sqrt(
    left.reduce((sum, channel, index) => sum + (channel - right[index]) ** 2, 0),
  );
}

function colorSaturation(value: string): number {
  const rgb = hexRgb(value);
  if (!rgb) return 0;
  const channels = rgb.map((channel) => channel / 255);
  const maximum = Math.max(...channels);
  const minimum = Math.min(...channels);
  return maximum === 0 ? 0 : (maximum - minimum) / maximum;
}

function chooseReadableColor(background: string, candidates: string[]): string {
  const valid = candidates.filter((candidate) => hexRgb(candidate) !== null);
  const best = valid
    .map((candidate) => ({ color: candidate, contrast: contrastRatio(background, candidate) }))
    .sort((left, right) => right.contrast - left.contrast)[0];
  if (best && best.contrast >= 4.5) return best.color;
  return relativeLuminance(background) < 0.42 ? "#FFFFFF" : "#171717";
}

function mixHex(first: string, second: string, amount: number): string {
  const left = hexRgb(first);
  const right = hexRgb(second);
  if (!left || !right) return first;
  const ratio = Math.max(0, Math.min(1, amount));
  const channels = left.map((channel, index) =>
    Math.round(channel * (1 - ratio) + right[index] * ratio),
  );
  return `#${channels.map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}

function minimumContrast(backgrounds: string[], foreground: string): number {
  return Math.min(...backgrounds.map((background) => contrastRatio(background, foreground)));
}

/** Keep image-derived text readable even when the sampled reference uses muted text. */
function resolveReadableText(
  backgrounds: string[],
  preferred: string | null | undefined,
  candidates: string[],
  minimum = 4.5,
): string {
  const ranked = uniqueColors([preferred, ...candidates])
    .filter((candidate) => hexRgb(candidate) !== null)
    .map((color) => ({ color, contrast: minimumContrast(backgrounds, color) }))
    .sort((left, right) => right.contrast - left.contrast);
  if (ranked[0] && ranked[0].contrast >= minimum) return ranked[0].color;
  const extremes = ["#FFFFFF", "#F4F6FF", "#171923", "#111827"]
    .map((color) => ({ color, contrast: minimumContrast(backgrounds, color) }))
    .sort((left, right) => right.contrast - left.contrast);
  return extremes[0].color;
}

/** Raise a reference accent's contrast without discarding its hue. */
function resolveVisibleAccent(background: string, candidate: string): string {
  if (!hexRgb(candidate) || !hexRgb(background)) return candidate;
  if (contrastRatio(background, candidate) >= 2.6 && colorSaturation(candidate) >= 0.16) {
    return candidate;
  }
  const target = relativeLuminance(background) < 0.42 ? "#FFFFFF" : "#111827";
  let best = candidate;
  let bestContrast = contrastRatio(background, candidate);
  for (const amount of [0.12, 0.2, 0.28, 0.36, 0.44, 0.52, 0.6, 0.68, 0.76]) {
    const mixed = mixHex(candidate, target, amount);
    const contrast = contrastRatio(background, mixed);
    if (contrast > bestContrast) {
      best = mixed;
      bestContrast = contrast;
    }
    if (contrast >= 2.6 && colorSaturation(mixed) >= 0.12) return mixed;
  }
  return best;
}

/** Make reference-derived plot gridlines visible but subordinate to the data. */
function resolveGridColor(background: string, preferred: string): string {
  if (!hexRgb(background) || !hexRgb(preferred)) return preferred;
  if (contrastRatio(background, preferred) >= 1.35) return preferred;
  const target = relativeLuminance(background) < 0.42 ? "#FFFFFF" : "#111827";
  for (const amount of [0.14, 0.2, 0.26, 0.32, 0.4]) {
    const mixed = mixHex(preferred, target, amount);
    if (contrastRatio(background, mixed) >= 1.35) return mixed;
  }
  return mixHex(background, target, 0.24);
}

function uniqueColors(values: Array<string | null | undefined>): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const value of values) {
    const normalized = safeColor(value);
    if (!normalized) continue;
    const key = normalized.toUpperCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(normalized);
  }
  return result;
}

/** Resolve every dashboard surface/color from the saved image-derived spec. */
export function resolveDashboardPalette(
  spec?: DashboardDesignSpec | null,
): ResolvedDashboardPalette {
  const source = spec?.palette;
  const measured = uniqueColors(source?.dominant_colors ?? []);
  const sampled = (index: number, fallback: string) =>
    measured[index] ?? measured[0] ?? fallback;

  const canvas = safeColor(source?.background) ?? sampled(0, referenceDashboardTheme.canvas);
  const surface = safeColor(source?.surface) ?? sampled(1, referenceDashboardTheme.surface);
  const surfaceBackgrounds = uniqueColors([canvas, surface]);
  const rawPrimary = safeColor(source?.primary) ?? sampled(2, referenceDashboardTheme.accent);
  const rawSecondary = safeColor(source?.secondary) ?? measured[3] ?? measured[1] ?? referenceDashboardTheme.accentCyan;
  const rawAccent = safeColor(source?.accent) ?? measured[4] ?? measured[2] ?? referenceDashboardTheme.positive;

  // The vision model can faithfully identify a muted text color from a photo
  // or screenshot that is not sufficiently readable on the dashboard surface.
  // Prefer reference colors, but enforce contrast for actual rendered text.
  const text = resolveReadableText(
    surfaceBackgrounds,
    safeColor(source?.text),
    [...measured, referenceDashboardTheme.text, "#FFFFFF", "#171923"],
    4.5,
  );
  const muted = resolveReadableText(
    surfaceBackgrounds,
    safeColor(source?.muted_text),
    [text, ...measured, referenceDashboardTheme.muted],
    4.5,
  );

  const primary = resolveVisibleAccent(surface, rawPrimary);
  const secondary = resolveVisibleAccent(surface, rawSecondary);
  const accent = resolveVisibleAccent(surface, rawAccent);
  const positive = resolveVisibleAccent(surface, safeColor(source?.positive) ?? accent);
  const warning = resolveVisibleAccent(surface, safeColor(source?.warning) ?? measured[7] ?? secondary);
  const danger = resolveVisibleAccent(surface, safeColor(source?.negative) ?? measured[8] ?? accent);

  const rawBorder = safeColor(source?.border) ?? measured[6] ?? measured[1] ?? surface;
  const border = resolveGridColor(surface, rawBorder);
  // Derive a subtle secondary surface from the sampled surface/accent rather
  // than picking an unrelated low-frequency pixel from the screenshot.
  const surfaceAlt = `color-mix(in srgb, ${surface} 88%, ${primary})`;
  const surfaceHighlight = primary;

  // Keep the reference's hue family, but reject background/text neutrals and
  // brighten muted accents enough to remain distinguishable on the plot area.
  const roleColors = uniqueColors([
    primary,
    secondary,
    accent,
    positive,
    warning,
    danger,
  ]);
  const sampledAccents = measured.filter(
    (color) => colorSaturation(color) >= 0.12
      && colorDistance(color, canvas) > 32
      && colorDistance(color, surface) > 28
      && colorDistance(color, text) > 36,
  );
  const selectedColorway = uniqueColors([...roleColors, ...sampledAccents])
    .map((color) => resolveVisibleAccent(surface, color))
    .filter((color) => colorSaturation(color) >= 0.12 && contrastRatio(surface, color) >= 2.2);

  // Only use this compact accessible set if the reference contains no usable
  // chromatic accents (for example, a monochrome wireframe screenshot).
  const fallbackColorway = relativeLuminance(surface) < 0.42
    ? ["#8EA2FF", "#61D7C4", "#F0C36C", "#F08CA7", "#B49AFF"]
    : ["#5144C6", "#087F78", "#A65F12", "#C0446B", "#5868B5"];

  return {
    canvas,
    surface,
    surfaceAlt,
    surfaceHighlight,
    text,
    muted,
    primary,
    secondary,
    accent,
    positive,
    warning,
    danger,
    border,
    colorway: selectedColorway.length
      ? selectedColorway
      : fallbackColorway,
  };
}

export function getDashboardColorway(spec?: DashboardDesignSpec | null): string[] {
  return [...resolveDashboardPalette(spec).colorway];
}

/** Apply the selected dashboard palette without discarding chart axis titles. */
export function withReferencePlotTheme(
  layout: PlotLayout = {},
  overrides: Partial<PlotTheme> = {},
): PlotLayout {
  const theme: PlotTheme = {
    text: referenceDashboardTheme.text,
    muted: referenceDashboardTheme.muted,
    grid: referenceDashboardTheme.grid,
    surfaceHighlight: referenceDashboardTheme.surfaceHighlight,
    accent: referenceDashboardTheme.accent,
    colorway: [...referenceDashboardTheme.colorway],
    ...overrides,
  };

  const axis = (existing: unknown) => {
    const current = asRecord(existing);
    const currentTitle = asRecord(current.title);
    const currentTitleFont = asRecord(currentTitle.font);
    const currentTickFont = asRecord(current.tickfont);
    return {
      ...current,
      color: theme.muted,
      gridcolor: theme.grid,
      zerolinecolor: theme.grid,
      linecolor: theme.grid,
      tickfont: { ...currentTickFont, color: theme.muted },
      title: {
        ...currentTitle,
        font: { ...currentTitleFont, color: theme.muted },
      },
    };
  };

  const currentLegend = asRecord(layout.legend);
  const currentLegendFont = asRecord(currentLegend.font);
  const currentFont = asRecord(layout.font);
  const currentMargin = asRecord(layout.margin);
  const currentHoverLabel = asRecord(layout.hoverlabel);
  const currentHoverFont = asRecord(currentHoverLabel.font);

  return {
    ...layout,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    // Keep the image-derived font family supplied by ResearchChart.
    font: { ...currentFont, color: theme.text },
    colorway: [...theme.colorway],
    xaxis: axis(layout.xaxis),
    yaxis: axis(layout.yaxis),
    legend: {
      ...currentLegend,
      font: { ...currentLegendFont, color: theme.muted },
      bgcolor: "rgba(0,0,0,0)",
    },
    margin: { t: 34, r: 20, b: 48, l: 52, ...currentMargin },
    hoverlabel: {
      ...currentHoverLabel,
      bgcolor: theme.surfaceHighlight,
      bordercolor: theme.accent,
      font: { ...currentHoverFont, color: theme.text },
    },
  };
}

/** CSS custom properties for the validated image-derived dashboard design. */
export function designSpecToCssVariables(
  spec?: DashboardDesignSpec | null,
): CSSProperties & { [key: `--${string}`]: string | undefined } {
  const palette = resolveDashboardPalette(spec);
  const layout = spec?.layout;
  const gridColumns = layout?.grid_columns == null
    ? 2
    : Math.max(1, Math.min(4, Math.round(layout.grid_columns)));
  const overviewColumns = Math.max(1, Math.min(3, gridColumns));
  const radius = layout?.corner_style === "sharp" ? 3
    : layout?.corner_style === "slightly_rounded" ? 7
      : layout?.corner_style === "pill" ? 20
        : layout?.corner_style === "rounded" ? 16 : 12;
  const gap = layout?.density === "compact" || layout?.spacing_scale === "tight" ? 10
    : layout?.density === "spacious" || layout?.spacing_scale === "generous" ? 20 : 15;

  return {
    "--db-primary": palette.primary,
    "--db-secondary": palette.secondary,
    "--db-accent": palette.accent,
    "--db-bg": palette.canvas,
    "--db-surface": palette.surface,
    "--db-surface-alt": palette.surfaceAlt,
    "--db-surface-highlight": palette.surfaceHighlight,
    "--db-text": palette.text,
    "--db-muted": palette.muted,
    "--db-border": palette.border,
    "--db-positive": palette.positive,
    "--db-warning": palette.warning,
    "--db-danger": palette.danger,
    "--db-grid": palette.border,
    "--db-button-text": chooseReadableColor(palette.primary, [palette.text, "#FFFFFF", "#171717"]),
    "--db-colorway": palette.colorway.join(", "),
    "--db-grid-columns": String(gridColumns),
    "--db-overview-columns": String(overviewColumns),
    // Treat the reference's grid column count as a preferred maximum. The
    // chart row uses flex-grow so sparse rows (including the final row) fill
    // the available width instead of leaving empty grid tracks.
    "--db-chart-basis": `${100 / gridColumns}%`,
    "--db-chart-min-width": gridColumns >= 4 ? "240px"
      : gridColumns === 3 ? "300px"
        : gridColumns === 2 ? "380px" : "520px",
    "--db-radius": `${radius}px`,
    "--db-gap": `${gap}px`,
  };
}
