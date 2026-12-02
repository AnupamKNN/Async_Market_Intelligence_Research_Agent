import pytest

from market_intelligence.services.agent_guardrails import (
    AgentGuardrailError,
    validate_dashboard_snapshot,
    validate_mcp_tool_registry,
    validate_research_question,
)


def test_question_is_trimmed_and_controlled():
    assert validate_research_question("  Summarize sales by month  ") == "Summarize sales by month"
    with pytest.raises(AgentGuardrailError):
        validate_research_question("bad\x00input")
    with pytest.raises(AgentGuardrailError):
        validate_research_question("x" * 5001)


def test_mcp_tool_registry_accepts_only_known_server_namespaces():
    tool = type("Tool", (), {"name": "analytics__get_sales_summary"})()
    assert "analytics__get_sales_summary" in validate_mcp_tool_registry([tool])
    unsafe = type("Tool", (), {"name": "shell__execute"})()
    with pytest.raises(AgentGuardrailError, match="namespace"):
        validate_mcp_tool_registry([unsafe])


def test_dashboard_contract_rejects_executable_or_unknown_fields():
    snapshot = {"title": "Monthly Sales", "charts": []}
    assert validate_dashboard_snapshot(snapshot)["title"] == "Monthly Sales"
    with pytest.raises(AgentGuardrailError, match="unsupported fields"):
        validate_dashboard_snapshot({**snapshot, "python_code": "print(1)"})


def test_dashboard_contract_rejects_unknown_chart_type():
    snapshot = {
        "title": "Monthly Sales",
        "charts": [{"chart_type": "python", "series": []}],
    }
    with pytest.raises(AgentGuardrailError, match="unsupported fields|unsupported type"):
        validate_dashboard_snapshot(snapshot)


def test_mcp_tool_registry_rejects_duplicate_names():
    first = type("Tool", (), {"name": "analytics__get_sales_summary"})()
    second = type("Tool", (), {"name": "analytics__get_sales_summary"})()
    with pytest.raises(AgentGuardrailError, match="Duplicate"):
        validate_mcp_tool_registry([first, second])


def test_dashboard_contract_rejects_non_finite_numbers():
    snapshot = {
        "title": "Invalid dashboard",
        "charts": [
            {
                "chart_type": "line",
                "series": [{"name": "Revenue", "data": [{"x": "Jan", "y": float("nan")}]}],
            }
        ],
    }
    with pytest.raises(AgentGuardrailError, match="valid JSON"):
        validate_dashboard_snapshot(snapshot)


def test_dashboard_contract_enforces_chart_limit():
    snapshot = {
        "title": "Large dashboard",
        "charts": [{"chart_type": "line", "series": []} for _ in range(17)],
    }
    with pytest.raises(AgentGuardrailError, match="at most 16"):
        validate_dashboard_snapshot(snapshot)
