import pytest

from market_intelligence.services.agent_guardrails import (
    AgentGuardrailError,
    validate_dashboard_snapshot,
)


def test_dashboard_contract_accepts_uploaded_dataset_chart_provenance():
    snapshot = {
        "title": "Regional Sales",
        "charts": [
            {
                "id": "uploaded-sales",
                "title": "Sales by Region",
                "chart_type": "bar",
                "x_axis_title": "Region",
                "y_axis_title": "Sales",
                "source": {
                    "kind": "uploaded_dataset",
                    "dataset_id": "dataset-123",
                },
                "series": [
                    {
                        "name": "Sales",
                        "render_as": "bar",
                        "data": [
                            {"x": "North", "y": 100, "metadata": {}}
                        ],
                    }
                ],
            }
        ],
    }

    validated = validate_dashboard_snapshot(snapshot)

    assert validated["charts"][0]["source"] == {
        "kind": "uploaded_dataset",
        "dataset_id": "dataset-123",
    }


def test_dashboard_contract_accepts_internal_chart_provenance():
    snapshot = {
        "title": "Internal Analytics",
        "charts": [
            {
                "chart_type": "line",
                "source": {"kind": "internal_analytics", "dataset_id": None},
                "series": [],
            }
        ],
    }

    validated = validate_dashboard_snapshot(snapshot)
    assert validated["charts"][0]["source"]["kind"] == "internal_analytics"


@pytest.mark.parametrize(
    "source",
    [
        {"kind": "uploaded_dataset"},
        {"kind": "uploaded_dataset", "dataset_id": "  "},
        {"kind": "unknown", "dataset_id": "dataset-123"},
        {
            "kind": "uploaded_dataset",
            "dataset_id": "dataset-123",
            "python_code": "x",
        },
        "uploaded_dataset",
    ],
)
def test_dashboard_contract_rejects_invalid_chart_provenance(source):
    snapshot = {
        "title": "Invalid provenance",
        "charts": [
            {"chart_type": "bar", "source": source, "series": []}
        ],
    }

    with pytest.raises(AgentGuardrailError, match="source|provenance|dataset ID"):
        validate_dashboard_snapshot(snapshot)
