"""Human-readable research report composition and progressive delivery helpers."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def _display_number(value: Any, *, decimals: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return str(value)
    if not number.is_finite():
        return str(value)
    if number == number.to_integral_value() and decimals == 0:
        return f"{number:,.0f}"
    return f"{number:,.{decimals}f}"


def _cell(value: Any) -> str:
    return str(value if value is not None else "—").replace("|", "\\|").replace("\n", " ")


def _percent(value: Any) -> str:
    if value is None:
        return "—"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return str(value)
    return f"{number:+.2f}%" if number > 0 else f"{number:.2f}%"


def _meaningful_text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = value.casefold()
    return not any(
        phrase in normalized
        for phrase in (
            "no specific business impact can be established",
            "the analysis addresses the research objectives using the retrieved evidence",
            "the language-model interpretation was unavailable",
            "the evidence_ids list is empty",
            "[value omitted]",
            "internal_data.",
            "collector assessment",
        )
    )


def build_human_readable_report(
    state: dict[str, Any],
    *,
    dataset_name: str | None = None,
) -> str:
    """Compose a conversational, evidence-grounded report with data tables."""

    question = str(state.get("question") or "your research question").strip()
    uploaded = state.get("uploaded_dataset_analytics") or {}
    uploaded_plan = state.get("uploaded_dataset_analytics_plan") or {}
    uploaded_is_primary = (
        isinstance(uploaded, dict)
        and uploaded.get("status") == "completed"
        and isinstance(uploaded.get("results"), list)
    )

    # When a user has attached a dataset, its results are the subject of the
    # report. The built-in Online Retail tools may also have run for the graph,
    # but their figures must never be presented as if they came from the upload.
    internal = {} if uploaded_is_primary else (state.get("internal_data") or {})
    if not isinstance(internal, dict):
        internal = {}

    overview = internal.get("dataset_overview") or {}
    sales = internal.get("sales_summary") or {}
    monthly = internal.get("monthly_sales_analysis") or {}
    products = internal.get("top_products") or []
    if isinstance(products, dict):
        products = products.get("result", [])
    products = [item for item in products if isinstance(item, dict)] if isinstance(products, list) else []

    trend = monthly.get("monthly_trend", []) if isinstance(monthly, dict) else []
    seasonality = monthly.get("seasonality", []) if isinstance(monthly, dict) else []
    anomaly_data = monthly.get("anomaly_analysis", {}) if isinstance(monthly, dict) else {}
    anomalies = anomaly_data.get("anomalies", []) if isinstance(anomaly_data, dict) else []
    findings = state.get("analyst_findings") or {}
    if not isinstance(findings, dict):
        findings = {}
    evidence = state.get("external_evidence") or []
    if not isinstance(evidence, list):
        evidence = []
    analysis = state.get("quantitative_analysis") or {}
    if not isinstance(analysis, dict):
        analysis = {}

    name = dataset_name or ("your uploaded dataset" if uploaded_is_primary else "the selected dataset")
    sections = [
        "# Here’s what I found",
        "",
        f"You asked me to look at: **{_cell(question)}**",
        "",
    ]

    if overview:
        record_count = overview.get("total_records")
        first = overview.get("first_transaction")
        last = overview.get("last_transaction")
        coverage = f"from **{first}** to **{last}**" if first and last else "over the available period"
        sections.append(
            f"I reviewed **{_display_number(record_count, decimals=0)} records** from **{_cell(name)}**, "
            f"covering {coverage}. The dataset also contains "
            f"**{_display_number(overview.get('unique_invoices'), decimals=0)} invoices**, "
            f"**{_display_number(overview.get('unique_products'), decimals=0)} products**, and "
            f"**{_display_number(overview.get('unique_customers'), decimals=0)} customers**."
        )
        sections.append("")

    if uploaded_is_primary:
        source_rows = uploaded.get("source_rows")
        matched_rows = uploaded.get("matched_rows")
        group_count = uploaded.get("group_count")
        returned_groups = uploaded.get("returned_group_count", len(uploaded.get("results", [])))
        sections.extend(
            [
                "## Your uploaded dataset",
                "",
                f"I analyzed **{_cell(name)}** for this question. I scanned **{_display_number(source_rows, decimals=0)} source rows**, "
                f"matched **{_display_number(matched_rows, decimals=0)} rows**, and found **{_display_number(group_count, decimals=0)} groups**.",
                "",
            ]
        )

        group_by = uploaded_plan.get("group_by", uploaded.get("group_by", [])) if isinstance(uploaded_plan, dict) else []
        aggregations = uploaded_plan.get("aggregations", uploaded.get("aggregations", [])) if isinstance(uploaded_plan, dict) else []
        result_rows = [row for row in uploaded.get("results", []) if isinstance(row, dict)]
        columns = list(group_by) + [
            item.get("name") for item in aggregations
            if isinstance(item, dict) and item.get("name")
        ]
        if not columns and result_rows:
            columns = list(result_rows[0])

        metric_names = [
            item.get("name") for item in aggregations
            if isinstance(item, dict) and item.get("name")
        ]
        if result_rows and metric_names:
            metric = metric_names[0]
            numeric_rows: list[tuple[dict[str, Any], Decimal]] = []
            for row in result_rows:
                try:
                    numeric_rows.append((row, Decimal(str(row.get(metric)))))
                except (InvalidOperation, ValueError, TypeError):
                    continue
            if numeric_rows:
                leading_row, leading_value = max(numeric_rows, key=lambda pair: pair[1])
                group_label = ", ".join(
                    f"{_cell(field.replace('_', ' ').title())}: {_cell(leading_row.get(field))}"
                    for field in group_by
                ) or "The leading group"
                sections.extend(
                    [
                        "### What stands out",
                        "",
                        f"**{group_label}** has the highest **{_cell(metric.replace('_', ' '))}** at **{_display_number(leading_value)}** among the returned groups.",
                        "",
                    ]
                )

        if columns and result_rows:
            sections.extend(
                [
                    "### Results by group",
                    "",
                    "| " + " | ".join(_cell(column.replace("_", " ").title()) for column in columns) + " |",
                    "|" + "|".join("---" for _ in columns) + "|",
                ]
            )
            for row in result_rows:
                sections.append("| " + " | ".join(_cell(row.get(column)) for column in columns) + " |")
            sections.append("")

        if uploaded.get("truncated"):
            sections.append(
                f"The table shows the first **{_display_number(returned_groups, decimals=0)}** groups; "
                f"the full analysis identified **{_display_number(group_count, decimals=0)} groups**."
            )
            sections.append("")

    kpis: list[tuple[str, Any, int]] = []
    if overview:
        kpis.extend(
            [
                ("Transaction rows", overview.get("total_records"), 0),
                ("Invoices", overview.get("unique_invoices"), 0),
                ("Products", overview.get("unique_products"), 0),
                ("Customers", overview.get("unique_customers"), 0),
                ("Countries", overview.get("unique_countries"), 0),
            ]
        )
    if sales:
        kpis.extend(
            [
                ("Net sales value", sales.get("net_line_value"), 2),
                ("Positive sales value", sales.get("positive_line_value"), 2),
                ("Returns and adjustments", sales.get("negative_adjustment_value"), 2),
            ]
        )
    if kpis:
        sections.extend(["## The headline numbers", "", "| What we measured | Result |", "|---|---:|"])
        sections.extend(
            f"| {_cell(label)} | {_display_number(value, decimals=places)} |"
            for label, value, places in kpis
        )
        sections.append("")

    if sales and sales.get("net_line_value") is not None:
        sections.append(
            "After returns and adjustments, the net transaction value was "
            f"**{_display_number(sales.get('net_line_value'))}**. "
            "This is the sales value recorded in the dataset; it should not be treated as independently verified accounting revenue."
        )
        sections.append("")

    if products and not uploaded_is_primary:
        sections.extend(["## Which products are leading", ""])
        first_product = products[0]
        first_product_name = first_product.get("description") or first_product.get("stock_code") or "The leading product"
        sections.append(
            f"The strongest product in the returned ranking is **{_cell(first_product_name)}**, "
            f"with a net line value of **{_display_number(first_product.get('net_line_value'))}**. "
            "The table below lets you search the list or sort it by any column."
        )
        sections.extend(
            [
                "",
                "| Stock code | Product | Net sales value | Share of positive sales |",
                "|---|---|---:|---:|",
            ]
        )
        for product in products:
            sections.append(
                f"| {_cell(product.get('stock_code'))} "
                f"| {_cell(product.get('description') or 'Description unavailable')} "
                f"| {_display_number(product.get('net_line_value'))} "
                f"| {_percent(product.get('positive_line_value_share_pct'))} |"
            )
        sections.append("")

    if trend and not uploaded_is_primary:
        valid_months = [item for item in trend if isinstance(item, dict) and item.get("net_line_value") is not None]
        peak = max(valid_months, key=lambda item: Decimal(str(item.get("net_line_value", 0)))) if valid_months else None
        if peak:
            sections.append(
                f"## How sales moved over time\n\nSales reached their highest point in **{_cell(peak.get('month_label'))}**, "
                f"at **{_display_number(peak.get('net_line_value'))}**. The monthly table gives the full picture, "
                "including month-to-month and year-over-year changes. Incomplete periods are clearly marked."
            )
            sections.append("")
        sections.extend(
            [
                "| Month | Net sales value | Change vs previous month | Change vs same month last year | Coverage |",
                "|---|---:|---:|---:|---|",
            ]
        )
        for item in trend:
            if not isinstance(item, dict):
                continue
            sections.append(
                f"| {_cell(item.get('month_label'))} "
                f"| {_display_number(item.get('net_line_value'))} "
                f"| {_percent(item.get('mom_change_pct'))} "
                f"| {_percent(item.get('yoy_change_pct'))} "
                f"| {'Complete' if item.get('is_complete_month') else 'Partial'} |"
            )
        sections.append("")

    if seasonality and not uploaded_is_primary:
        strongest = max(
            (item for item in seasonality if isinstance(item, dict) and item.get("seasonal_index_pct") is not None),
            key=lambda item: Decimal(str(item.get("seasonal_index_pct", 0))),
            default=None,
        )
        sections.append("## When sales tend to be strongest")
        sections.append("")
        if strongest:
            sections.append(
                f"Across the complete periods available, **{_cell(strongest.get('calendar_month'))}** "
                f"has the strongest average seasonal pattern, at **{_display_number(strongest.get('seasonal_index_pct'))}%** "
                "of the overall reference average. This is a descriptive pattern in the observed data, not a forecast."
            )
            sections.append("")
        sections.extend(
            [
                "| Calendar month | Average net value | Relative to average | Periods observed |",
                "|---|---:|---:|---:|",
            ]
        )
        for item in seasonality:
            if not isinstance(item, dict):
                continue
            sections.append(
                f"| {_cell(item.get('calendar_month'))} "
                f"| {_display_number(item.get('average_net_line_value'))} "
                f"| {_display_number(item.get('seasonal_index_pct'))}% "
                f"| {_display_number(item.get('months_observed'), decimals=0)} |"
            )
        sections.append("")

    if anomalies and not uploaded_is_primary:
        sections.extend(
            [
                "## Months that stood out",
                "",
                "The following months were flagged as unusually high or low compared with the rest of the observed monthly pattern:",
                "",
                "| Month | Net line value | What stood out |",
                "|---|---:|---|",
            ]
        )
        for item in anomalies:
            if not isinstance(item, dict):
                continue
            direction = str(item.get("direction") or "unusual").replace("high", "higher than usual").replace("low", "lower than usual")
            sections.append(
                f"| {_cell(item.get('month_label'))} | {_display_number(item.get('net_line_value'))} | {_cell(direction)} |"
            )
        sections.append("")

    if uploaded and not uploaded_is_primary and isinstance(uploaded.get("results"), list) and uploaded.get("results"):
        group_by = uploaded_plan.get("group_by", []) if isinstance(uploaded_plan, dict) else []
        aggregations = uploaded_plan.get("aggregations", []) if isinstance(uploaded_plan, dict) else []
        columns = list(group_by) + [item.get("name") for item in aggregations if isinstance(item, dict) and item.get("name")]
        if columns:
            sections.extend(["## A closer look at the groups", ""])
            sections.extend(["| " + " | ".join(_cell(column) for column in columns) + " |", "|" + "|".join("---" for _ in columns) + "|"])
            for row in uploaded["results"]:
                sections.append("| " + " | ".join(_cell(row.get(column)) for column in columns) + " |")
            sections.append("")

    # Prefer useful Analyst prose; avoid leaking internal field names/status language.
    finding_items = findings.get("findings", [])
    if not isinstance(finding_items, list):
        finding_items = []
    useful_findings = [item for item in finding_items if isinstance(item, dict) and _meaningful_text(item.get("finding"))]
    if useful_findings and not uploaded_is_primary:
        sections.extend(["## What this means", ""])
        for item in useful_findings:
            sections.extend([f"### {_cell(item.get('objective') or 'Finding')}", "", str(item.get("finding", "")).strip(), ""])
            implication = item.get("business_implication")
            if _meaningful_text(implication):
                sections.extend([f"**Why it matters:** {str(implication).strip()}", ""])

    recommendations = findings.get("recommendations", []) if isinstance(findings, dict) else []
    recommendations = [item for item in recommendations if _meaningful_text(item)] if isinstance(recommendations, list) else []
    if recommendations and not uploaded_is_primary:
        sections.extend(["## Practical next steps", ""])
        sections.extend(f"- {str(item).strip()}" for item in recommendations)
        sections.append("")

    if evidence:
        sections.extend(["## Market context and sources", ""])
        sections.append(
            "I also found the following external sources. Treat them as context to investigate, "
            "rather than independently verified facts."
        )
        sections.append("")
        for item in evidence:
            if not isinstance(item, dict):
                continue
            title = _cell(item.get("title") or "External source")
            publisher = _cell(item.get("publisher") or item.get("provider") or "Publisher not listed")
            url = item.get("source_url")
            sections.append(f"- **[{title}]({url})** — {publisher}" if url else f"- **{title}** — {publisher}")
            if item.get("excerpt"):
                sections.append(f"  - {str(item['excerpt']).strip()[:350]}")
        sections.append("")
    elif not state.get("include_external", False):
        sections.extend(
            [
                "## A note on sources",
                "",
                "This report is based on the selected dataset. External market research was not requested, "
                "so the conclusions describe the data itself rather than comparing it with outside benchmarks.",
                "",
            ]
        )
    else:
        sections.extend(
            [
                "## A note on sources",
                "",
                "External research was requested, but no external sources could be retrieved for this run. "
                "The findings below therefore rely on the available dataset only.",
                "",
            ]
        )

    limitations: list[str] = []
    if isinstance(findings.get("limitations"), list) and not uploaded_is_primary:
        limitations.extend(item for item in findings["limitations"] if isinstance(item, str))
    if isinstance(monthly, dict) and isinstance(monthly.get("limitations"), list):
        limitations.extend(item for item in monthly["limitations"] if isinstance(item, str))
    if uploaded and isinstance(uploaded.get("limitations"), list):
        limitations.extend(item for item in uploaded["limitations"] if isinstance(item, str))
    if sales and not uploaded_is_primary:
        limitations.append("Sales values reflect the way transactions are recorded in this dataset; they are not independently verified accounting revenue.")
    unique_limitations = list(dict.fromkeys(item.strip() for item in limitations if item.strip()))
    if unique_limitations:
        sections.extend(["## What to keep in mind", ""])
        sections.extend(f"- {item}" for item in unique_limitations)
        sections.append("")

    if analysis.get("reconciliation_passed") is True and not uploaded_is_primary:
        sections.extend(
            [
                "## A quick confidence check",
                "",
                "The main transaction totals reconciled successfully, so the reported net value agrees with the underlying positive transactions and adjustments.",
                "",
            ]
        )

    sections.append("You can explore the charts below to inspect the patterns visually. Tables in this report can be searched and sorted by column.")
    return "\n".join(sections).strip() + "\n"


def iter_report_chunks(report: str, *, max_chars: int = 112) -> list[str]:
    """Split a completed report into readable SSE chunks, keeping line breaks."""

    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    chunks: list[str] = []
    for line in report.splitlines(keepends=True):
        if not line:
            continue
        for offset in range(0, len(line), max_chars):
            chunks.append(line[offset : offset + max_chars])
    return chunks
