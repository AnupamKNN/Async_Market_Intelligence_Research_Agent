import base64

import pytest

from market_intelligence.core.config import Settings
from market_intelligence.schemas.dashboard_design import DashboardDesignSpec
from market_intelligence.services import reference_image_analyzer as analyzer
from market_intelligence.services.reference_image_analyzer import (
    _build_image_content_blocks,
)


@pytest.mark.parametrize(
    ("provider", "expected_type"),
    [
        ("ollama", "image"),
        ("groq", "image_url"),
        ("openai", "image_url"),
    ],
)
def test_builds_provider_specific_image_content(
    tmp_path,
    provider,
    expected_type,
):
    image_bytes = b"test-image-content"
    image_path = tmp_path / "reference.png"
    image_path.write_bytes(image_bytes)

    blocks = _build_image_content_blocks(
        [(image_path, "image/png")],
        provider,
    )

    assert len(blocks) == 2
    assert blocks[0]["type"] == "text"
    assert blocks[1]["type"] == expected_type

    expected_base64 = base64.b64encode(image_bytes).decode("ascii")

    if provider == "ollama":
        assert blocks[1]["base64"] == expected_base64
        assert blocks[1]["mime_type"] == "image/png"
    else:
        assert blocks[1]["image_url"]["url"] == (
            f"data:image/png;base64,{expected_base64}"
        )


def test_rejects_unsupported_mime_type(tmp_path):
    image_path = tmp_path / "reference.gif"
    image_path.write_bytes(b"test-image-content")

    with pytest.raises(ValueError, match="unsupported MIME type"):
        _build_image_content_blocks(
            [(image_path, "image/gif")],
            "openai",
        )


def test_rejects_missing_image_file(tmp_path):
    image_path = tmp_path / "missing.png"

    with pytest.raises(ValueError, match="no longer available"):
        _build_image_content_blocks(
            [(image_path, "image/png")],
            "ollama",
        )


def test_rejects_empty_image_file(tmp_path):
    image_path = tmp_path / "empty.png"
    image_path.write_bytes(b"")

    with pytest.raises(ValueError, match="is empty"):
        _build_image_content_blocks(
            [(image_path, "image/png")],
            "openai",
        )

@pytest.mark.parametrize("provider", ["ollama", "groq", "openai"])
async def test_analyze_reference_images_uses_selected_vision_model(
    tmp_path,
    monkeypatch,
    provider,
):
    image_path = tmp_path / "dashboard.png"
    image_path.write_bytes(b"test-image-bytes")

    settings = Settings.model_construct(
        reference_vision_llm_provider=provider,
        reference_vision_llm_model="selected-vision-model",
        reference_vision_llm_temperature=0.0,
        reference_vision_llm_max_completion_tokens=2048,
        reference_image_max_per_request=5,
    )

    calls = {}

    expected_spec = DashboardDesignSpec(
        design_summary="A balanced analytics dashboard with a light theme.",
        confidence=0.95,
    )

    class FakeChatModel:
        pass

    async def fake_invoke_structured_output(
        received_model,
        schema,
        messages,
        received_provider,
    ):
        calls["adapter_model"] = received_model
        calls["schema"] = schema
        calls["messages"] = messages
        calls["adapter_provider"] = received_provider
        return expected_spec.model_dump(mode="python")

    def fake_create_chat_model(
        received_settings,
        *,
        provider,
        model,
        temperature,
        max_completion_tokens,
    ):
        calls["settings"] = received_settings
        calls["provider"] = provider
        calls["model"] = model
        calls["temperature"] = temperature
        calls["max_completion_tokens"] = max_completion_tokens
        return FakeChatModel()

    monkeypatch.setattr(
        analyzer,
        "create_chat_model",
        fake_create_chat_model,
    )
    monkeypatch.setattr(
        analyzer,
        "invoke_structured_output",
        fake_invoke_structured_output,
    )

    result = await analyzer.analyze_reference_images(
        settings,
        [(image_path, "image/png")],
    )

    assert isinstance(result, DashboardDesignSpec)
    assert result.design_summary == expected_spec.design_summary

    assert calls["settings"] is settings
    assert calls["provider"] == provider
    assert calls["model"] == "selected-vision-model"
    assert calls["temperature"] == 0.0
    assert calls["max_completion_tokens"] == 2048

    assert calls["adapter_model"] is not None
    assert calls["schema"] is DashboardDesignSpec
    assert calls["adapter_provider"] == provider

    messages = calls["messages"]
    assert len(messages) == 2
    assert "visual design" in messages[0].content.lower()

    human_content = messages[1].content
    assert isinstance(human_content, list)

    image_blocks = [
        block
        for block in human_content
        if block.get("type") in {"image", "image_url"}
    ]
    assert len(image_blocks) == 1






async def test_analyze_reference_images_rejects_empty_image_list():
    settings = Settings.model_construct(
        reference_vision_llm_provider="ollama",
        reference_vision_llm_model="qwen3.5:9b",
        reference_image_max_per_request=5,
    )

    with pytest.raises(ValueError, match="At least one reference image"):
        await analyzer.analyze_reference_images(settings, [])


async def test_analyze_reference_images_enforces_image_count_limit(tmp_path):
    image_path = tmp_path / "dashboard.png"
    image_path.write_bytes(b"test-image")

    settings = Settings.model_construct(
        reference_vision_llm_provider="ollama",
        reference_vision_llm_model="qwen3.5:9b",
        reference_image_max_per_request=1,
    )

    images = [
        (image_path, "image/png"),
        (image_path, "image/png"),
    ]

    with pytest.raises(ValueError, match="exceeds the configured limit"):
        await analyzer.analyze_reference_images(settings, images)
