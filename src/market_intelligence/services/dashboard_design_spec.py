"""Validated dashboard design tokens for reference-image-driven rendering.

This module deliberately extracts presentation only. It must not generate data,
KPI names, chart values, or dataset fields from a design reference image.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class DashboardPalette:
    canvas: str = "#111633"
    surface: str = "#1D2452"
    surface_alt: str = "#252E66"
    surface_highlight: str = "#303B7A"
    text: str = "#F3F5FF"
    muted: str = "#AAB2D8"
    accent: str = "#777BFF"
    accent_cyan: str = "#6DDDE0"
    positive: str = "#54C8A2"
    warning: str = "#E8B75E"
    danger: str = "#F07189"
    grid: str = "#39416F"


@dataclass(frozen=True)
class DashboardDesignSpec:
    theme: str = "dark"
    layout_pattern: str = "left_rail_kpis_main_and_right_panel"
    density: str = "compact"
    radius_px: int = 14
    spacing_px: int = 16
    palette: DashboardPalette = DashboardPalette()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_design_spec(raw: dict[str, Any] | None) -> DashboardDesignSpec:
    """Validate AI-extracted style tokens; fall back safely on malformed output."""
    fallback = DashboardDesignSpec()
    if not isinstance(raw, dict):
        return fallback
    palette_raw = raw.get("palette") if isinstance(raw.get("palette"), dict) else {}
    palette_values: dict[str, str] = {}
    for field_name, default in asdict(fallback.palette).items():
        candidate = palette_raw.get(field_name, default)
        palette_values[field_name] = candidate if isinstance(candidate, str) and HEX.fullmatch(candidate) else default
    try:
        palette = DashboardPalette(**palette_values)
        radius = int(raw.get("radius_px", fallback.radius_px))
        spacing = int(raw.get("spacing_px", fallback.spacing_px))
        return DashboardDesignSpec(
            theme="dark" if raw.get("theme", "dark") == "dark" else "light",
            layout_pattern=(
                raw.get("layout_pattern")
                if raw.get("layout_pattern") in {
                    "left_rail_kpis_main_and_right_panel",
                    "top_nav_kpis_two_column",
                    "wide_single_column",
                }
                else fallback.layout_pattern
            ),
            density=raw.get("density") if raw.get("density") in {"compact", "comfortable"} else fallback.density,
            radius_px=max(6, min(radius, 28)),
            spacing_px=max(8, min(spacing, 32)),
            palette=palette,
        )
    except (TypeError, ValueError):
        return fallback


def design_reference_prompt() -> str:
    return """Inspect the supplied reference image and return a JSON design specification.
Extract PRESENTATION ONLY: light/dark mode, layout pattern, density, spacing,
corner radius, and approximate six-digit HEX palette values.
Do not extract or reuse data, KPI labels, chart types, numbers, product names,
visitor counts, revenue, dates, or category labels visible in the image.
The application will populate the design with the selected user's dataset.
Use fields: theme, layout_pattern, density, radius_px, spacing_px, palette.
Allowed layout_pattern values: left_rail_kpis_main_and_right_panel,
top_nav_kpis_two_column, wide_single_column.
Allowed palette keys: canvas, surface, surface_alt, surface_highlight, text,
muted, accent, accent_cyan, positive, warning, danger, grid."""
