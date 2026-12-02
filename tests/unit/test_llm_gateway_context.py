from market_intelligence.services.llm_gateway import (
    build_llm_run_config,
    llm_execution_context,
)


def test_llm_run_config_contains_correlation_without_raw_user_id():
    with llm_execution_context(
        job_id="job-123", user_id="private-user-id", task_mode="dashboard",
        conversation_id="conversation-123",
    ):
        config = build_llm_run_config("groq", "llama-test")
    metadata = config["metadata"]
    assert metadata["job_id"] == "job-123"
    assert metadata["task_mode"] == "dashboard"
    assert metadata["conversation_id"] == "conversation-123"
    assert metadata["user_ref"] != "private-user-id"
    assert "private-user-id" not in repr(config)


def test_llm_run_context_is_reset_after_scope():
    with llm_execution_context(job_id="inside"):
        assert build_llm_run_config("ollama")["metadata"]["job_id"] == "inside"
    assert "job_id" not in build_llm_run_config("ollama")["metadata"]
