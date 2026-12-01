import pytest

from market_intelligence.orchestration.analyst import (
    _build_objective_evidence_context,
    _build_shared_evidence_catalogue,
)


@pytest.fixture
def sample_internal_data():
    return {
        "dataset_overview": {
            "total_records": 1000,
            "unique_invoices": 500,
            "unique_products": 100,
            "unique_customers": 300,
            "unique_countries": 20,
            "missing_customer_ids": 10,
            "negative_quantity_rows": 2,
            "negative_price_rows": 1,
            "total_line_value": "25000.00",
            "first_transaction": "2010-01-01",
            "last_transaction": "2011-12-31",
        },
        "monthly_sales_analysis": {
            "monthly_trend": [
                {
                    "month": "2010-01",
                    "net_line_value": 10000.0,
                },
            ],
        },
        "top_products": {
            "products": [
                {"stock_code": "A", "net_line_value": 5000.0},
            ],
        },
    }


@pytest.fixture
def sample_external_records():
    return [
        {
            "evidence_id": "ev_cpi_001",
            "provider": "FRED",
            "evidence_type": "quantitative",
            "title": "Consumer Price Index",
            "publisher": "Federal Reserve Bank of St. Louis",
            "source_url": "https://fred.stlouisfed.org/series/CPIAUCSL",
            "observation_start": "2010-01-01",
            "excerpt": "Consumer price observations.",
            "data": {
                "series_id": "CPIAUCSL",
                "value": 217.488,
                "units": "Index 1982-1984=100",
            },
        },
        {
            "evidence_id": "ev_gdp_001",
            "provider": "FRED",
            "title": "Gross Domestic Product",
            "data": {
                "series_id": "GDP",
                "value": 14764.61,
                "units": "Billions of Dollars",
            },
        },
    ]


def test_context_includes_actual_internal_source_contents(
    sample_internal_data,
):
    context = _build_objective_evidence_context(
        internal_sources=[
            "dataset_overview",
            "monthly_sales_analysis",
        ],
        evidence_ids=[],
        internal_data=sample_internal_data,
        external_records=[],
        collector_assessment={
            "status": "fulfilled",
            "explanation": "Internal evidence supports the objective.",
        },
    )

    assert context["internal_evidence"]["dataset_overview"]["total_records"] == 1000

    assert (
        context["internal_evidence"]["monthly_sales_analysis"]
        ["monthly_trend"][0]["net_line_value"]
        == 10000.0
    )

    assert "top_products" not in context["internal_evidence"]


def test_context_preserves_external_numeric_values(
    sample_external_records,
    sample_internal_data,
):
    context = _build_objective_evidence_context(
        internal_sources=[],
        evidence_ids=["ev_cpi_001"],
        internal_data=sample_internal_data,
        external_records=sample_external_records,
        collector_assessment={
            "status": "fulfilled",
            "explanation": "CPI observations were retrieved.",
        },
    )

    evidence = context["external_evidence"][0]

    assert evidence["evidence_id"] == "ev_cpi_001"
    assert evidence["data"]["series_id"] == "CPIAUCSL"
    assert evidence["data"]["value"] == 217.488
    assert evidence["data"]["units"] == "Index 1982-1984=100"


def test_context_preserves_exact_external_evidence_references(
    sample_external_records,
    sample_internal_data,
):
    context = _build_objective_evidence_context(
        internal_sources=[],
        evidence_ids=["ev_gdp_001", "ev_cpi_001"],
        internal_data=sample_internal_data,
        external_records=sample_external_records,
        collector_assessment={"status": "fulfilled"},
    )

    assert [
        item["evidence_id"]
        for item in context["external_evidence"]
    ] == ["ev_gdp_001", "ev_cpi_001"]


def test_context_excludes_unselected_external_evidence(
    sample_external_records,
    sample_internal_data,
):
    context = _build_objective_evidence_context(
        internal_sources=[],
        evidence_ids=["ev_cpi_001"],
        internal_data=sample_internal_data,
        external_records=sample_external_records,
        collector_assessment={"status": "fulfilled"},
    )

    assert len(context["external_evidence"]) == 1
    assert context["external_evidence"][0]["evidence_id"] == "ev_cpi_001"


def test_context_rejects_unknown_external_evidence_ids(
    sample_internal_data,
):
    with pytest.raises(ValueError, match="Unknown external evidence IDs"):
        _build_objective_evidence_context(
            internal_sources=[],
            evidence_ids=["fabricated_id"],
            internal_data=sample_internal_data,
            external_records=[],
            collector_assessment={"status": "fulfilled"},
        )


def test_context_rejects_unavailable_internal_sources():
    with pytest.raises(ValueError, match="Unavailable internal evidence"):
        _build_objective_evidence_context(
            internal_sources=["missing_source"],
            evidence_ids=[],
            internal_data={},
            external_records=[],
            collector_assessment={"status": "unsupported"},
        )

def test_monthly_internal_context_is_compacted_without_losing_period_coverage():
    monthly = {
        "start_date": "2010-01-01",
        "end_date": "2011-12-31",
        "monthly_trend": [
            {
                "month": f"2010-{month:02d}",
                "month_label": f"Month {month}",
                "net_line_value": str(month * 100),
                "mom_change_pct": "1.5",
                "yoy_change_pct": None,
                "is_complete_month": True,
                "unneeded_payload": "x" * 1000,
            }
            for month in range(1, 13)
        ],
        "seasonality": [
            {
                "calendar_month": f"Month {month}",
                "seasonal_index_pct": str(90 + month),
                "months_observed": 2,
                "years_observed": [2010, 2011],
            }
            for month in range(1, 13)
        ],
        "anomaly_analysis": {
            "status": "evaluated",
            "method": "modified_z_score_mad",
            "months_evaluated": 12,
            "anomalies": [],
        },
        "limitations": ["A limitation."],
    }

    context = _build_objective_evidence_context(
        internal_sources=["monthly_sales_analysis"],
        evidence_ids=[],
        internal_data={"monthly_sales_analysis": monthly},
        external_records=[],
        collector_assessment={"status": "fulfilled"},
    )

    compact = context["internal_evidence"]["monthly_sales_analysis"]
    assert len(compact["monthly_trend"]) == 8
    assert compact["monthly_trend"][0]["month"] == "2010-01"
    assert compact["monthly_trend"][-1]["month"] == "2010-12"
    assert len(compact["seasonality"]) == 12
    assert "unneeded_payload" not in compact["monthly_trend"][0]


def test_external_evidence_context_preserves_provenance_and_compacts_data(
    sample_internal_data,
):
    record = {
        "evidence_id": "ev_cpi_001",
        "provider": "FRED",
        "evidence_type": "economic_series",
        "title": "Consumer Price Index",
        "publisher": "FRED",
        "source_url": "https://fred.stlouisfed.org/series/CPIAUCSL",
        "excerpt": "CPI observation details." * 100,
        "data": {
            "series_id": "CPIAUCSL",
            "observation_date": "2010-01-01",
            "value": "217.488",
            "units": "Index",
            "large_raw_payload": "x" * 1000,
        },
    }

    context = _build_objective_evidence_context(
        internal_sources=[],
        evidence_ids=["ev_cpi_001"],
        internal_data=sample_internal_data,
        external_records=[record],
        collector_assessment={"status": "fulfilled"},
    )

    evidence = context["external_evidence"][0]
    assert evidence["evidence_id"] == "ev_cpi_001"
    assert evidence["source_url"] == record["source_url"]
    assert evidence["data"]["value"] == "217.488"
    assert "large_raw_payload" not in evidence["data"]
    assert len(evidence["excerpt"]) <= 450



def test_shared_catalogue_deduplicates_sources_and_external_evidence(
    sample_internal_data,
    sample_external_records,
):
    tasks = [
        {
            "internal_source_refs": ["dataset_overview", "monthly_sales_analysis"],
            "external_evidence_refs": ["ev_cpi_001"],
        },
        {
            "internal_source_refs": ["dataset_overview", "top_products"],
            "external_evidence_refs": ["ev_cpi_001", "ev_gdp_001"],
        },
    ]

    catalogue = _build_shared_evidence_catalogue(
        objective_tasks=tasks,
        internal_data=sample_internal_data,
        external_records=sample_external_records,
    )

    assert list(catalogue["internal_evidence"]) == [
        "dataset_overview",
        "monthly_sales_analysis",
        "top_products",
    ]
    assert list(catalogue["external_evidence"]) == [
        "ev_cpi_001",
        "ev_gdp_001",
    ]
    assert catalogue["external_evidence"]["ev_cpi_001"]["data"]["value"] == 217.488


def test_shared_catalogue_rejects_unknown_external_reference(sample_internal_data):
    with pytest.raises(ValueError, match="Unknown external evidence IDs"):
        _build_shared_evidence_catalogue(
            objective_tasks=[
                {"internal_source_refs": [], "external_evidence_refs": ["unknown"]}
            ],
            internal_data=sample_internal_data,
            external_records=[],
        )
