import base64

import pytest
from PIL import Image, ImageDraw

from market_intelligence.core.config import Settings
from market_intelligence.schemas.dashboard_design import DashboardDesignSpec
from market_intelligence.services import reference_image_analyzer as analyzer
from market_intelligence.services.reference_image_analyzer import (
    _build_image_content_blocks,
    _fallback_design_spec,
    _sanitize_design_spec,
    extract_reference_palette,
)
from market_intelligence.services.structured_output import StructuredOutputError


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


def test_extract_reference_palette_uses_colors_present_in_image(tmp_path):
    image_path = tmp_path / "reference.png"
    image = Image.new("RGB", (240, 80), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 59, 79), fill="#17243C")
    draw.rectangle((60, 0, 119, 79), fill="#6B5CE7")
    draw.rectangle((120, 0, 179, 79), fill="#35C7B0")
    draw.rectangle((180, 0, 239, 79), fill="#F4F5F8")
    image.save(image_path, format="PNG")

    palette = extract_reference_palette([(image_path, "image/png")])

    assert len(palette) >= 3
    assert {"#17243C", "#6B5CE7", "#35C7B0", "#F4F5F8"}.issubset(
        set(palette)
    )


def test_sanitized_design_spec_uses_measured_reference_palette():
    candidate = DashboardDesignSpec(
        design_summary="Temporary model response.",
        palette={
            "primary": "#FF0000",
            "secondary": "#00FF00",
            "accent": "#0000FF",
            "background": "#111111",
            "surface": "#222222",
            "text": "#FFFFFF",
            "dominant_colors": ["#FF0000", "#00FF00"],
        },
        confidence=0.9,
    )
    measured = ["#17243C", "#6B5CE7", "#35C7B0", "#F4F5F8"]

    result = _sanitize_design_spec(candidate, measured)

    assert result.palette.dominant_colors == measured
    assert result.palette.primary in measured
    assert result.palette.secondary in measured
    assert result.palette.background in measured
    assert result.palette.surface in measured
    assert result.palette.text in measured


def test_fallback_design_spec_uses_only_measured_image_colors():
    measured = ["#17243C", "#6B5CE7", "#35C7B0", "#F4F5F8"]

    result = _fallback_design_spec(measured)

    assert result.palette.dominant_colors == measured
    for color in (
        result.palette.primary,
        result.palette.secondary,
        result.palette.accent,
        result.palette.background,
        result.palette.surface,
        result.palette.text,
        result.palette.muted_text,
        result.palette.border,
    ):
        assert color in measured
    assert result.confidence == 0.25
    assert "standard" in result.design_summary.lower()


@pytest.mark.parametrize("provider", ["ollama", "groq", "openai"])
async def test_analyze_reference_images_uses_selected_vision_model(
    tmp_path,
    monkeypatch,
    provider,
):
    image_path = tmp_path / "dashboard.png"
    reference_image = Image.new("RGB", (160, 80), "#17243C")
    draw = ImageDraw.Draw(reference_image)
    draw.rectangle((0, 0, 79, 79), fill="#6B5CE7")
    draw.rectangle((80, 0, 159, 79), fill="#35C7B0")
    reference_image.save(image_path, format="PNG")

    settings = Settings.model_construct(
        reference_vision_llm_provider=provider,
        reference_vision_llm_model="selected-vision-model",
        reference_vision_llm_temperature=0.0,
        reference_vision_llm_max_completion_tokens=2048,
        reference_vision_llm_context_length=8192,
        reference_image_max_per_request=5,
        # This test verifies model selection; disable the shared gateway retry
        # policy explicitly rather than relying on the Settings default (2).
        llm_max_retries=0,
    )

    calls = {}

    expected_spec = DashboardDesignSpec(
        design_summary="Supplier Compliance Stats dashboard for a vendor network.",
        components=[
            {
                "kind": "chart",
                "content_role": "Supplier compliance status by partner",
                "placement": "upper content row",
                "visual_notes": "Green and red partner compliance chart",
                "chart_form": "bar",
            }
        ],
        confidence=0.95,
    )

    class FakeChatModel:
        pass

    async def fake_invoke_structured_output(
        received_model,
        schema,
        messages,
        received_provider,
        *,
        max_retries=0,
    ):
        calls["adapter_model"] = received_model
        calls["schema"] = schema
        calls["messages"] = messages
        calls["adapter_provider"] = received_provider
        calls["max_retries"] = max_retries
        return expected_spec.model_dump(mode="python")

    def fake_create_chat_model(
        received_settings,
        *,
        provider,
        model,
        temperature,
        max_completion_tokens,
        context_length,
    ):
        calls["settings"] = received_settings
        calls["provider"] = provider
        calls["model"] = model
        calls["temperature"] = temperature
        calls["max_completion_tokens"] = max_completion_tokens
        calls["context_length"] = context_length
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
    assert "visual styling follows" in result.design_summary.lower()
    assert "supplier" not in result.design_summary.lower()
    assert result.components[0].content_role == "Chart area"
    assert result.components[0].visual_notes is None
    assert result.components[0].placement == "upper content row"
    assert "#6B5CE7" in result.palette.dominant_colors
    assert "#35C7B0" in result.palette.dominant_colors

    assert calls["settings"] is settings
    assert calls["provider"] == provider
    assert calls["model"] == "selected-vision-model"
    assert calls["temperature"] == 0.0
    assert calls["max_completion_tokens"] == 2048
    assert calls["context_length"] == (8192 if provider == "ollama" else None)

    assert calls["adapter_model"] is not None
    assert calls["schema"] is DashboardDesignSpec
    assert calls["adapter_provider"] == provider
    assert calls["max_retries"] == 0

    messages = calls["messages"]
    assert len(messages) == 2
    assert "visual design" in messages[0].content.lower()
    assert "ignore the literal wording" in messages[0].content.lower()
    assert "never from the reference image's business domain" in messages[0].content.lower()

    human_content = messages[1].content
    assert isinstance(human_content, list)
    assert "Measured pixel palette" in human_content[0]["text"]

    image_blocks = [
        block
        for block in human_content
        if block.get("type") in {"image", "image_url"}
    ]
    assert len(image_blocks) == 1


async def test_analyze_reference_images_falls_back_when_vision_output_is_truncated(
    tmp_path,
    monkeypatch,
):
    image_path = tmp_path / "dashboard.png"
    reference_image = Image.new("RGB", (160, 80), "#17243C")
    draw = ImageDraw.Draw(reference_image)
    draw.rectangle((0, 0, 79, 79), fill="#6B5CE7")
    draw.rectangle((80, 0, 159, 79), fill="#35C7B0")
    reference_image.save(image_path, format="PNG")

    settings = Settings.model_construct(
        reference_vision_llm_provider="ollama",
        reference_vision_llm_model="selected-vision-model",
        reference_vision_llm_temperature=0.0,
        reference_vision_llm_max_completion_tokens=4096,
        reference_vision_llm_context_length=8192,
        reference_image_max_per_request=5,
        llm_max_retries=0,
    )

    monkeypatch.setattr(
        analyzer,
        "create_chat_model",
        lambda *_args, **_kwargs: object(),
    )

    async def truncated_response(*_args, **_kwargs):
        raise StructuredOutputError(
            "ollama returned an empty structured response (finish_reason=length)."
        )

    monkeypatch.setattr(analyzer, "invoke_structured_output", truncated_response)

    result = await analyzer.analyze_reference_images(
        settings,
        [(image_path, "image/png")],
    )

    assert isinstance(result, DashboardDesignSpec)
    assert result.confidence == 0.25
    assert "#6B5CE7" in result.palette.dominant_colors
    assert "#35C7B0" in result.palette.dominant_colors
    assert result.layout.canvas_type == "unknown"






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
