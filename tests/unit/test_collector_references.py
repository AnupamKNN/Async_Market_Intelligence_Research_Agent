import pytest

from market_intelligence.orchestration.collector import (
    _find_internal_source_for_reference,
    _normalize_and_validate_evidence_references,
    _normalize_objective_evidence_ids,
)
from market_intelligence.schemas.collector import (
    CollectorFindings,
    ObjectiveAssessment,
)


def make_findings(evidence_ids: list[str]) -> CollectorFindings:
    return CollectorFindings(
        retrieved_sources=["internal"],
        objective_assessments=[
            ObjectiveAssessment(
                objective="Analyze monthly retail sales",
                status="partially_fulfilled",
                evidence_ids=evidence_ids,
                internal_sources=[],
                explanation="Monthly observations were retrieved.",
            )
        ],
    )


def test_month_labels_are_recovered_as_internal_references():
    findings = make_findings(["2010-01", "2010-02"])

    internal_data = {
        "monthly_sales_analysis": {
            "monthly_trend": [
                {"month": "2010-01"},
                {"month": "2010-02"},
            ]
        }
    }

    _normalize_and_validate_evidence_references(
        findings,
        internal_data,
        [],
    )

    assessment = findings.objective_assessments[0]

    assert assessment.evidence_ids == []
    assert assessment.internal_sources == ["monthly_sales_analysis"]


def test_valid_external_evidence_ids_are_preserved():
    findings = make_findings(["fred_123"])

    _normalize_and_validate_evidence_references(
        findings,
        {"sales_summary": {"net_line_value": "1000"}},
        [{"evidence_id": "fred_123"}],
    )

    assert findings.objective_assessments[0].evidence_ids == ["fred_123"]


def test_unknown_external_evidence_ids_are_rejected():
    findings = make_findings(["invented_evidence_id"])

    with pytest.raises(ValueError, match="unknown external evidence IDs"):
        _normalize_and_validate_evidence_references(
            findings,
            {"sales_summary": {"net_line_value": "1000"}},
            [],
        )


def test_prefixed_internal_data_key_is_recovered_from_exact_internal_data():
    findings = make_findings(["internal:monthly_transactions"])

    internal_data = {
        "monthly_sales_analysis": {
            "monthly_transactions": [
                {"month": "2010-01", "transaction_count": 120},
            ],
        },
    }

    _normalize_and_validate_evidence_references(
        findings,
        internal_data,
        [],
    )

    assessment = findings.objective_assessments[0]

    assert assessment.evidence_ids == []
    assert assessment.internal_sources == ["monthly_sales_analysis"]


def test_unknown_prefixed_internal_reference_is_rejected():
    findings = make_findings(["internal:made_up_source"])

    with pytest.raises(ValueError, match="unknown external evidence IDs"):
        _normalize_and_validate_evidence_references(
            findings,
            {
                "monthly_sales_analysis": {
                    "monthly_transactions": [],
                },
            },
            [],
        )


def test_monthly_summary_alias_is_recovered():
    findings = make_findings(["monthly_summary"])

    internal_data = {
        "monthly_sales_analysis": {
            "monthly_trend": [
                {"month": "2010-01", "sales": 1000},
            ],
        },
    }

    _normalize_and_validate_evidence_references(
        findings,
        internal_data,
        [],
    )

    assessment = findings.objective_assessments[0]

    assert assessment.evidence_ids == []
    assert assessment.internal_sources == ["monthly_sales_analysis"]


def test_monthly_summary_alias_is_rejected_when_source_unavailable():
    findings = make_findings(["monthly_summary"])

    with pytest.raises(ValueError, match="unknown external evidence IDs"):
        _normalize_and_validate_evidence_references(
            findings,
            {"sales_summary": {"net_line_value": 1000}},
            [],
        )


def test_prefixed_monthly_transactions_alias_is_recovered():
    findings = make_findings(["internal:monthly_transactions"])

    # Representative structure returned by get_monthly_sales_analysis.
    internal_data = {
        "monthly_sales_analysis": {
            "monthly_trend": [
                {
                    "month_start": "2010-01-01",
                    "transaction_lines": 120,
                    "unique_invoices": 100,
                },
            ],
            "seasonality": [],
            "anomaly_analysis": {
                "status": "insufficient_history",
                "anomalies": [],
            },
            "limitations": [],
        },
    }

    _normalize_and_validate_evidence_references(
        findings,
        internal_data,
        [],
    )

    assessment = findings.objective_assessments[0]

    assert assessment.evidence_ids == []
    assert assessment.internal_sources == ["monthly_sales_analysis"]


def test_prefixed_monthly_transactions_alias_requires_available_source():
    findings = make_findings(["internal:monthly_transactions"])

    with pytest.raises(ValueError, match="unknown external evidence IDs"):
        _normalize_and_validate_evidence_references(
            findings,
            {"sales_summary": {"net_line_value": "1000"}},
            [],
        )

def test_internal_reference_resolver_returns_unique_source():
    internal_data = {
        "sales_summary": {
            "latest_month": "2010-01",
        },
        "monthly_sales_analysis": {
            "monthly_trend": [
                {"month": "2010-02"},
            ],
        },
    }

    assert (
        _find_internal_source_for_reference("2010-01", internal_data)
        == "sales_summary"
    )


def test_internal_reference_resolver_rejects_ambiguous_source():
    internal_data = {
        "sales_summary": {
            "latest_month": "2010-01",
        },
        "monthly_sales_analysis": {
            "monthly_trend": [
                {"month": "2010-01"},
            ],
        },
    }

    with pytest.raises(ValueError, match="Ambiguous internal reference"):
        _find_internal_source_for_reference("2010-01", internal_data)


def test_internal_reference_resolver_returns_none_for_unknown_reference():
    assert (
        _find_internal_source_for_reference(
            "unknown-value",
            {"sales_summary": {"net_sales": 1000}},
        )
        is None
    )


def test_ambiguous_internal_reference_is_rejected_by_validator():
    findings = make_findings(["2010-01"])

    internal_data = {
        "sales_summary": {
            "latest_month": "2010-01",
        },
        "monthly_sales_analysis": {
            "monthly_trend": [
                {"month": "2010-01"},
            ],
        },
    }

    with pytest.raises(ValueError, match="Ambiguous internal reference"):
        _normalize_and_validate_evidence_references(
            findings,
            internal_data,
            [],
        )

def test_internal_objective_discards_external_reference_labels():
    assert _normalize_objective_evidence_ids(
        ["monthly_data"],
        [],
    ) == []


def test_objective_preserves_valid_external_evidence_ids():
    result = _normalize_objective_evidence_ids(
        ["gnews-001"],
        [{"evidence_id": "gnews-001"}],
    )

    assert result == ["gnews-001"]


def test_objective_rejects_external_ids_not_in_its_context():
    with pytest.raises(
        ValueError,
        match="not supplied to this objective",
    ):
        _normalize_objective_evidence_ids(
            ["gnews-999"],
            [{"evidence_id": "gnews-001"}],
        )


def test_objective_deduplicates_valid_external_evidence_ids():
    result = _normalize_objective_evidence_ids(
        ["gnews-001", "gnews-001"],
        [{"evidence_id": "gnews-001"}],
    )

    assert result == ["gnews-001"]