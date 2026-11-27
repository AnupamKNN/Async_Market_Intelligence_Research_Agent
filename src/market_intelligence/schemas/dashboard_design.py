"""Validated visual design specification derived from reference images."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DashboardColorPalette(BaseModel):
    """Visual color tokens, without business-data semantics."""

    model_config = ConfigDict(extra="forbid")

    primary: str | None = Field(default=None, max_length=40)
    secondary: str | None = Field(default=None, max_length=40)
    accent: str | None = Field(default=None, max_length=40)
    background: str | None = Field(default=None, max_length=40)
    surface: str | None = Field(default=None, max_length=40)
    text: str | None = Field(default=None, max_length=40)
    muted_text: str | None = Field(default=None, max_length=40)
    border: str | None = Field(default=None, max_length=40)
    positive: str | None = Field(default=None, max_length=40)
    negative: str | None = Field(default=None, max_length=40)
    warning: str | None = Field(default=None, max_length=40)

    dominant_colors: list[str] = Field(default_factory=list, max_length=12)


class DashboardTypography(BaseModel):
    """Typography and text hierarchy."""

    model_config = ConfigDict(extra="forbid")

    heading_font_family: str | None = Field(default=None, max_length=100)
    body_font_family: str | None = Field(default=None, max_length=100)
    heading_weight: str | None = Field(default=None, max_length=40)
    body_weight: str | None = Field(default=None, max_length=40)
    heading_scale: str | None = Field(default=None, max_length=100)
    body_scale: str | None = Field(default=None, max_length=100)
    hierarchy_notes: list[str] = Field(default_factory=list, max_length=12)


class DashboardLayout(BaseModel):
    """Overall canvas, navigation and layout characteristics."""

    model_config = ConfigDict(extra="forbid")

    canvas_type: Literal[
        "dashboard",
        "analytics_application",
        "report",
        "unknown",
    ] = "unknown"

    orientation: Literal[
        "landscape",
        "portrait",
        "mixed",
        "unknown",
    ] = "unknown"

    density: Literal[
        "compact",
        "balanced",
        "spacious",
        "unknown",
    ] = "unknown"

    grid_columns: int | None = Field(default=None, ge=1, le=24)
    has_sidebar: bool | None = None

    sidebar_position: Literal["left", "right", "none", "unknown"] = "unknown"
    header_style: Literal[
        "fixed",
        "sticky",
        "static",
        "minimal",
        "unknown",
    ] = "unknown"

    navigation_style: Literal[
        "sidebar",
        "top",
        "tabs",
        "none",
        "unknown",
    ] = "unknown"

    content_alignment: Literal[
        "left",
        "centered",
        "full_width",
        "mixed",
        "unknown",
    ] = "unknown"

    spacing_scale: Literal[
        "tight",
        "moderate",
        "generous",
        "unknown",
    ] = "unknown"

    card_style: Literal[
        "flat",
        "outlined",
        "elevated",
        "glass",
        "mixed",
        "unknown",
    ] = "unknown"

    corner_style: Literal[
        "sharp",
        "slightly_rounded",
        "rounded",
        "pill",
        "mixed",
        "unknown",
    ] = "unknown"

    visual_hierarchy: str | None = Field(default=None, max_length=1000)


class DashboardComponent(BaseModel):
    """A visual component and its relative arrangement."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[
        "header",
        "navigation",
        "kpi_group",
        "chart",
        "table",
        "filter",
        "text",
        "summary",
        "other",
    ]

    content_role: str = Field(min_length=1, max_length=150)

    placement: str | None = Field(default=None, max_length=200)

    relative_width: float | None = Field(default=None, ge=0, le=1)
    relative_height: float | None = Field(default=None, ge=0, le=1)

    emphasis: Literal["low", "medium", "high"] = "medium"

    chart_form: Literal[
        "line",
        "bar",
        "area",
        "donut",
        "pie",
        "scatter",
        "mixed",
        "other",
    ] | None = None

    visual_notes: str | None = Field(default=None, max_length=1000)


class DashboardResponsiveBehavior(BaseModel):
    """Responsive layout observations and adaptation guidance."""

    model_config = ConfigDict(extra="forbid")

    desktop: str | None = Field(default=None, max_length=1000)
    tablet: str | None = Field(default=None, max_length=1000)
    mobile: str | None = Field(default=None, max_length=1000)

    mobile_navigation: Literal[
        "collapsed_sidebar",
        "bottom_navigation",
        "top_navigation",
        "none",
        "unknown",
    ] = "unknown"

    card_stacking: str | None = Field(default=None, max_length=500)


class DashboardDesignSpec(BaseModel):
    """Versioned dashboard design specification inferred from references."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1

    design_summary: str = Field(min_length=1, max_length=1500)

    layout: DashboardLayout = Field(default_factory=DashboardLayout)
    palette: DashboardColorPalette = Field(
        default_factory=DashboardColorPalette
    )
    typography: DashboardTypography = Field(
        default_factory=DashboardTypography
    )

    components: list[DashboardComponent] = Field(
        default_factory=list,
        max_length=40,
    )

    styling_guidelines: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    responsive: DashboardResponsiveBehavior = Field(
        default_factory=DashboardResponsiveBehavior
    )

    confidence: float = Field(ge=0, le=1)
