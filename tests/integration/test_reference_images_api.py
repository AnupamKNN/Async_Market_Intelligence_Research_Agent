from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from market_intelligence.api.app import app
from market_intelligence.api.v1.dependencies import get_authenticated_session
from market_intelligence.api.v1.endpoints import reference_images as reference_images_endpoint
from market_intelligence.services.auth_security import generate_token, hash_token
from market_intelligence.services.reference_image_storage import (
    ReferenceImageTooLargeError,
    ReferenceImageUploadError,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def authenticated_session():
    user_id = uuid4()
    csrf_token = generate_token()

    async def override_session():
        return {
            "user_id": user_id,
            "csrf_token_hash": hash_token(csrf_token),
        }

    app.dependency_overrides[get_authenticated_session] = override_session

    yield user_id, csrf_token

    app.dependency_overrides.pop(get_authenticated_session, None)


def authenticate_client(client, csrf_token):
    client.cookies.set("mi_csrf", csrf_token)
    return {"X-CSRF-Token": csrf_token}


def make_registered_upload(user_id):
    image_id = uuid4()

    database_record = {
        "id": image_id,
        "user_id": user_id,
        "original_filename": "dashboard.png",
        "storage_key": f"{user_id}/{image_id.hex}.png",
        "mime_type": "image/png",
        "file_size_bytes": 1024,
        "checksum_sha256": "a" * 64,
        "width": 1920,
        "height": 1080,
        "created_at": datetime.now(UTC),
    }

    return image_id, database_record


def test_upload_reference_image_returns_metadata(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    user_id, csrf_token = authenticated_session
    captured = {}

    image_id, database_record = make_registered_upload(user_id)

    async def fake_register(upload, **kwargs):
        captured["filename"] = upload.filename
        captured["content_type"] = upload.content_type
        captured.update(kwargs)

        return None, database_record

    monkeypatch.setattr(
        reference_images_endpoint,
        "register_reference_image_upload",
        fake_register,
    )

    content = b"test-reference-image-content"

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                content,
                "image/png",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 201, response.text

    payload = response.json()

    assert payload["image_id"] == str(image_id)
    assert payload["original_filename"] == "dashboard.png"
    assert payload["mime_type"] == "image/png"
    assert payload["file_size_bytes"] == 1024
    assert payload["checksum_sha256"] == "a" * 64
    assert payload["width"] == 1920
    assert payload["height"] == 1080
    assert payload["created_at"] is not None

    assert captured["filename"] == "dashboard.png"
    assert captured["content_type"] == "image/png"
    assert captured["user_id"] == user_id
    assert captured["pool"] is app.state.db_pool
    assert captured["settings"] is app.state.settings


def test_upload_reference_image_rejects_missing_authentication(
    client: TestClient,
) -> None:
    client.cookies.delete("mi_session")

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                b"test-image",
                "image/png",
            )
        },
    )

    assert response.status_code == 401


def test_upload_reference_image_rejects_invalid_csrf(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session
    called = False

    async def fake_register(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(
        reference_images_endpoint,
        "register_reference_image_upload",
        fake_register,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                b"test-image",
                "image/png",
            )
        },
    )

    assert response.status_code == 403
    assert called is False


def test_upload_reference_image_returns_413_for_oversized_file(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_register(*args, **kwargs):
        raise ReferenceImageTooLargeError(
            "Upload exceeds the configured image-size limit."
        )

    monkeypatch.setattr(
        reference_images_endpoint,
        "register_reference_image_upload",
        fake_register,
    )

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                b"test-image",
                "image/png",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 413
    assert response.json()["detail"] == (
        "Upload exceeds the configured image-size limit."
    )


@pytest.mark.parametrize(
    "error_message",
    [
        "Unsupported image format.",
        "The uploaded file is not a valid image.",
        "The filename extension does not match the image format.",
    ],
)
def test_upload_reference_image_returns_422_for_invalid_image(
    client: TestClient,
    authenticated_session,
    monkeypatch,
    error_message: str,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_register(*args, **kwargs):
        raise ReferenceImageUploadError(error_message)

    monkeypatch.setattr(
        reference_images_endpoint,
        "register_reference_image_upload",
        fake_register,
    )

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                b"invalid-image-content",
                "image/png",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 422
    assert response.json()["detail"] == error_message


def test_upload_reference_image_hides_internal_errors(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_register(*args, **kwargs):
        raise RuntimeError("Internal database connection details.")

    monkeypatch.setattr(
        reference_images_endpoint,
        "register_reference_image_upload",
        fake_register,
    )

    response = client.post(
        "/api/v1/reference-images",
        files={
            "file": (
                "dashboard.png",
                b"test-image",
                "image/png",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to process the reference-image upload."
    )