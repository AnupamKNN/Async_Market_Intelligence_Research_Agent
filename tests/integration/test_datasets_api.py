from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from market_intelligence.api.app import app
from market_intelligence.api.v1.dependencies import get_authenticated_session
from market_intelligence.api.v1.endpoints import datasets as datasets_endpoint
from market_intelligence.ingestion.dataset_parser import (
    DatasetProfile,
    ParsedColumn,
)
from market_intelligence.services.auth_security import generate_token, hash_token
from market_intelligence.services.dataset_ingestion import (
    DatasetTooLargeError,
    DatasetUploadError,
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


def make_registered_upload(user_id):
    dataset_id = uuid4()

    profile = DatasetProfile(
        row_count=2,
        column_count=2,
        columns=(
            ParsedColumn(
                ordinal_position=0,
                column_name="Product",
                normalized_name="product",
                inferred_type="string",
                null_count=0,
                distinct_count=2,
            ),
            ParsedColumn(
                ordinal_position=1,
                column_name="Revenue",
                normalized_name="revenue",
                inferred_type="number",
                null_count=0,
                distinct_count=2,
            ),
        ),
    )

    stored_file = SimpleNamespace(
        dataset_id=dataset_id,
        profile=profile,
    )

    database_record = {
        "id": dataset_id,
        "user_id": user_id,
        "name": "Quarterly Sales",
        "original_filename": "sales.csv",
        "file_format": "csv",
        "mime_type": "text/csv",
        "file_size_bytes": 55,
        "checksum_sha256": "a" * 64,
        "status": "ready",
        "row_count": 2,
        "column_count": 2,
        "created_at": datetime.now(UTC),
    }

    return SimpleNamespace(
        stored_file=stored_file,
        database_record=database_record,
    )


def authenticate_client(client, csrf_token):
    client.cookies.set("mi_csrf", csrf_token)
    return {"X-CSRF-Token": csrf_token}


def test_upload_dataset_returns_profile_for_authenticated_user(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    user_id, csrf_token = authenticated_session
    captured = {}
    result = make_registered_upload(user_id)

    async def fake_ingest(upload, **kwargs):
        captured["filename"] = upload.filename
        captured.update(kwargs)
        return result

    monkeypatch.setattr(
        datasets_endpoint,
        "ingest_dataset_upload",
        fake_ingest,
    )

    content = b"Product,Revenue\nLaptop,100\nKeyboard,50\n"

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                content,
                "text/csv",
            )
        },
        data={"name": "Quarterly Sales"},
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 201, response.text

    payload = response.json()

    assert payload["dataset_id"] == str(result.stored_file.dataset_id)
    assert payload["name"] == "Quarterly Sales"
    assert payload["original_filename"] == "sales.csv"
    assert payload["file_format"] == "csv"
    assert payload["status"] == "ready"
    assert payload["row_count"] == 2
    assert payload["column_count"] == 2

    assert payload["columns"][0]["column_name"] == "Product"
    assert payload["columns"][0]["inferred_type"] == "string"

    assert payload["columns"][1]["column_name"] == "Revenue"
    assert payload["columns"][1]["inferred_type"] == "number"

    assert captured["filename"] == "sales.csv"
    assert captured["user_id"] == user_id
    assert captured["name"] == "Quarterly Sales"
    assert captured["pool"] is app.state.db_pool
    assert captured["settings"] is app.state.settings


def test_upload_dataset_rejects_missing_authentication(
    client: TestClient,
) -> None:
    client.cookies.delete("mi_session")

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                b"Product\nLaptop\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 401


def test_upload_dataset_rejects_invalid_csrf(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session
    called = False

    async def fake_ingest(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(
        datasets_endpoint,
        "ingest_dataset_upload",
        fake_ingest,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                b"Product\nLaptop\n",
                "text/csv",
            )
        },
    )

    assert response.status_code == 403
    assert called is False


def test_upload_dataset_returns_413_for_oversized_file(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_ingest(*args, **kwargs):
        raise DatasetTooLargeError("Upload exceeds the configured limit.")

    monkeypatch.setattr(
        datasets_endpoint,
        "ingest_dataset_upload",
        fake_ingest,
    )

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                b"Product\nLaptop\n",
                "text/csv",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Upload exceeds the configured limit."


@pytest.mark.parametrize(
    "error_message",
    [
        "Unsupported file format.",
        "The uploaded file is invalid.",
    ],
)
def test_upload_dataset_returns_422_for_invalid_upload(
    client: TestClient,
    authenticated_session,
    monkeypatch,
    error_message: str,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_ingest(*args, **kwargs):
        raise DatasetUploadError(error_message)

    monkeypatch.setattr(
        datasets_endpoint,
        "ingest_dataset_upload",
        fake_ingest,
    )

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                b"Product\nLaptop\n",
                "text/csv",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 422
    assert response.json()["detail"] == error_message


def test_upload_dataset_hides_internal_database_errors(
    client: TestClient,
    authenticated_session,
    monkeypatch,
) -> None:
    _, csrf_token = authenticated_session

    async def fake_ingest(*args, **kwargs):
        raise RuntimeError("Internal database connection details.")

    monkeypatch.setattr(
        datasets_endpoint,
        "ingest_dataset_upload",
        fake_ingest,
    )

    response = client.post(
        "/api/v1/datasets",
        files={
            "file": (
                "sales.csv",
                b"Product\nLaptop\n",
                "text/csv",
            )
        },
        headers=authenticate_client(client, csrf_token),
    )

    assert response.status_code == 500
    assert response.json()["detail"] == "Unable to process the dataset upload."
    assert "connection details" not in response.text
