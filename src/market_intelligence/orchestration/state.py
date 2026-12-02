"""Shared state contract for the market intelligence research graph."""

import operator
from typing import Annotated, Any, TypedDict


class ResearchState(TypedDict, total=False):
    """State passed between LangGraph research nodes."""

    # User input
    question: str
    task_mode: str
    requested_sources: list[str]
    start_date: str | None
    end_date: str | None
    fred_series_ids: list[str]
    news_query: str | None
    max_articles: int
    product_limit: int
    conversation_memory: list[dict[str, str]]

    # Research planning
    retrieval_mode: str
    include_internal: bool
    include_external: bool
    include_news: bool
    planned_fred_series: list[str]
    planned_news_query: str | None
    target_geography: str | None
    planned_historical_fred_series: list[str]
    planned_current_fred_series: list[str]

    # Dataset context
    dataset_overview: dict[str, Any]
    effective_start_date: str | None
    effective_end_date: str | None
    date_range_valid: bool

    # Retrieval results
    internal_data: dict[str, Any]
    external_bundles: list[dict[str, Any]]
    external_evidence: list[dict[str, Any]]

    # Evidence and quantitative analytics
    evidence_grade: dict[str, Any]
    research_quality: dict[str, Any]
    quantitative_analysis: dict[str, Any]

    # Uploaded dataset analytics
    uploaded_dataset_analytics_plan: dict[str, Any]
    uploaded_dataset_analytics: dict[str, Any]
    uploaded_dataset_analytics_status: str

    # Dashboard design context
    dashboard_design_spec: dict[str, Any]

    # Agent outputs
    collector_findings: dict[str, Any]
    analyst_findings: dict[str, Any]
    supervisor_decision: dict[str, Any]
    synthesis_context: dict[str, Any]

    # CRAG
    crag_status: str
    crag_attempts: int
    crag_reason: str
    crag_corrected_news_query: str

    # Final output
    report: str
    synthesis_mode: str

    # Parallel branches and agent failures
    errors: Annotated[list[str], operator.add]
