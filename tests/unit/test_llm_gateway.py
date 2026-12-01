
from market_intelligence.core.config import Settings
from market_intelligence.services import llm_gateway


def test_ollama_gateway_forwards_reasoning_false(monkeypatch):
    captured = {}

    class FakeChatOllama:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            captured.update(kwargs)

    monkeypatch.setattr(
        llm_gateway,
        "ChatOllama",
        FakeChatOllama,
    )

    settings = Settings.model_construct(
        ollama_base_url="http://localhost:11434",
    )

    model = llm_gateway.create_chat_model(
        settings,
        provider="ollama",
        model="qwen3.5:9b",
        temperature=0.0,
        max_completion_tokens=3072,
        context_length=8192,
        reasoning=False,
    )

    assert isinstance(model, FakeChatOllama)
    assert captured["reasoning"] is False
    assert captured["num_predict"] == 3072
    assert captured["num_ctx"] == 8192
    assert captured["temperature"] == 0.0


def test_ollama_gateway_preserves_default_reasoning_setting(monkeypatch):
    captured = {}

    class FakeChatOllama:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(
        llm_gateway,
        "ChatOllama",
        FakeChatOllama,
    )

    settings = Settings.model_construct(
        ollama_base_url="http://localhost:11434",
    )

    llm_gateway.create_chat_model(
        settings,
        provider="ollama",
        model="qwen3.5:9b",
    )

    assert captured["reasoning"] is None
    assert "num_ctx" not in captured
