from market_intelligence.services.research_report import (
    build_human_readable_report,
    iter_report_chunks,
)


def test_report_uses_conversational_summary_and_data_led_sections():
    state = {
        "question": "Analyze sales performance and top products.",
        "internal_data": {
            "dataset_overview": {
                "total_records": 1000,
                "unique_invoices": 500,
                "unique_products": 20,
                "unique_customers": 100,
                "unique_countries": 5,
                "first_transaction": "2020-01-01",
                "last_transaction": "2021-12-31",
            },
            "sales_summary": {
                "positive_line_value": 120000,
                "negative_adjustment_value": -5000,
                "net_line_value": 115000,
                "transaction_lines": 1000,
            },
            "top_products": [
                {
                    "stock_code": "A1",
                    "description": "Popular Product",
                    "net_line_value": 50000,
                    "positive_line_value_share_pct": 42.5,
                }
            ],
            "monthly_sales_analysis": {
                "monthly_trend": [
                    {
                        "month_label": "Jan 2021",
                        "net_line_value": 10000,
                        "mom_change_pct": 10,
                        "yoy_change_pct": None,
                        "is_complete_month": True,
                    },
                    {
                        "month_label": "Feb 2021",
                        "net_line_value": 15000,
                        "mom_change_pct": 50,
                        "yoy_change_pct": None,
                        "is_complete_month": True,
                    },
                ],
                "seasonality": [
                    {
                        "calendar_month": "February",
                        "average_net_line_value": 15000,
                        "seasonal_index_pct": 125,
                        "months_observed": 2,
                    }
                ],
                "anomaly_analysis": {
                    "anomalies": [
                        {
                            "month_label": "Feb 2021",
                            "net_line_value": 15000,
                            "direction": "high",
                        }
                    ]
                },
            },
        },
        "analyst_findings": {
            "findings": [
                {
                    "objective": "Understand product performance",
                    "finding": "The leading product contributes a substantial share of positive sales.",
                    "business_implication": "Keep the product visible and monitor stock availability.",
                }
            ],
            "recommendations": ["Review inventory cover for the leading products."],
        },
        "quantitative_analysis": {"reconciliation_passed": True},
        "external_evidence": [],
        "include_external": False,
    }

    report = build_human_readable_report(state, dataset_name="Online Retail")

    assert "# Here’s what I found" in report
    assert "I reviewed **1,000 records** from **Online Retail**" in report
    assert "Sales reached their highest point in **Feb 2021**" in report
    assert "Popular Product" in report
    assert "Review inventory cover" in report
    assert "retrieval mode" not in report.casefold()
    assert "internal_data." not in report
    assert "Evidence IDs" not in report


def test_report_mentions_when_external_research_was_not_requested():
    report = build_human_readable_report(
        {"question": "Summarize this file.", "internal_data": {}, "external_evidence": [], "include_external": False}
    )

    assert "External market research was not requested" in report


def test_report_chunks_reassemble_without_losing_content():
    report = "# Report\n\nA long explanation with a table.\n| A | B |\n| 1 | 2 |\n"
    chunks = iter_report_chunks(report, max_chars=8)

    assert "".join(chunks) == report
    assert all(0 < len(chunk) <= 8 for chunk in chunks)


def test_iter_report_chunks_preserves_markdown_table_row_boundaries():
    report = (
        "### Top products\n\n"
        "| Product | Net value |\n"
        "|---|---:|\n"
        "| Product A | 125.50 |\n"
        "| Product B | 90.00 |\n"
    )

    assert "".join(iter_report_chunks(report)) == report
    assert any(chunk.endswith("\n") for chunk in iter_report_chunks(report))
