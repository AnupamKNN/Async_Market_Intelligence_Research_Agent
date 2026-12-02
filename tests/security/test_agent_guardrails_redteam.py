from market_intelligence.services.agent_guardrails import (
    AgentGuardrailError,
    validate_dashboard_snapshot,
    validate_mcp_tool_registry,
)


def test_red_team_unknown_tool_namespace_is_rejected():
    injected_tool = type("Tool", (), {"name": "admin__delete_user_data"})()
    try:
        validate_mcp_tool_registry([injected_tool])
    except AgentGuardrailError:
        return
    raise AssertionError("Unexpected tool namespace was accepted")


def test_red_team_dashboard_code_payload_is_rejected():
    unsafe_dashboard = {"title": "Injected", "charts": [], "script": "fetch('/secrets')"}
    try:
        validate_dashboard_snapshot(unsafe_dashboard)
    except AgentGuardrailError:
        return
    raise AssertionError("Dashboard executable field was accepted")
