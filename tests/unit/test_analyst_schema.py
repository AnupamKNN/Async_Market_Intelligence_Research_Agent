import pytest
from pydantic import ValidationError

from market_intelligence.schemas.analyst import analyst_findings_schema_for_objectives


def finding(objective: str) -> dict:
    return {
        "objective": objective,
        "status": "supported",
        "finding": "The retrieved evidence supports the requested assessment.",
        "supporting_fields": [],
        "business_implication": "The result can inform business planning.",
        "limitation": None,
    }


def payload(findings: list[dict]) -> dict:
    return {
        "executive_summary": "The retrieved evidence supports the requested analysis.",
        "findings": findings,
        "recommendations": [],
        "limitations": [],
        "confidence": "medium",
    }


@pytest.mark.parametrize("count", [1, 2, 5, 8])
def test_dynamic_analyst_schema_requires_exact_finding_count(count: int):
    schema = analyst_findings_schema_for_objectives(count)
    result = schema.model_validate(
        payload([finding(f"Objective {chr(65 + index)}") for index in range(count)])
    )
    assert len(result.findings) == count


def test_dynamic_analyst_schema_rejects_missing_finding():
    schema = analyst_findings_schema_for_objectives(5)
    with pytest.raises(ValidationError):
        schema.model_validate(payload([finding("Objective A")]))


def test_dynamic_analyst_schema_rejects_extra_finding():
    schema = analyst_findings_schema_for_objectives(2)
    with pytest.raises(ValidationError):
        schema.model_validate(
            payload([finding("Objective A"), finding("Objective B"), finding("Objective C")])
        )
