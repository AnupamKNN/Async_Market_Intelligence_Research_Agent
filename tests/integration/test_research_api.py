import json
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from market_intelligence.api.app import app
from market_intelligence.api.v1.dependencies import get_authenticated_session
from market_intelligence.api.v1.endpoints import (
    conversations as conversations_endpoint,
)
from market_intelligence.api.v1.endpoints import (
    research as research_endpoint,
)
from market_intelligence.services.auth_security import generate_token, hash_token
from market_intelligence.services.research_queue import event_stream_key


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


@pytest.fixture(autouse=True)
def use_local_model_default_without_cloud_credentials(monkeypatch):
    """Unconfigured test users inherit the safe local model default."""

    async def fake_get_user_model_context(settings, pool, user_id):
        safe_settings = settings.model_copy(
            update={"groq_api_key": None, "openai_api_key": None}
        )
        return SimpleNamespace(
            settings=safe_settings,
            configured_providers=frozenset(),
            catalogue=SimpleNamespace(
                default_provider="ollama",
                default_model="qwen3.5:9b",
                providers=[
                    SimpleNamespace(
                        provider="ollama",
                        configured=True,
                        available=True,
                        models=[
                            SimpleNamespace(
                                model_id="qwen3.5:9b",
                                available=True,
                                supports_research=True,
                            )
                        ],
                    )
                ],
            ),
        )

    monkeypatch.setattr(
        research_endpoint,
        "get_user_model_context",
        fake_get_user_model_context,
    )


def mock_personal_groq_key(monkeypatch):
    """Simulate a user who saved their own Groq key in Settings."""

    async def fake_get_user_model_context(settings, pool, user_id):
        from pydantic import SecretStr

        user_settings = settings.model_copy(
            update={"groq_api_key": SecretStr("test-user-groq-key")}
        )
        return SimpleNamespace(
            settings=user_settings,
            configured_providers=frozenset({"groq"}),
            catalogue=SimpleNamespace(
                default_provider="groq",
                default_model="qwen/qwen3.8-27b",
            ),
        )

    monkeypatch.setattr(
        research_endpoint,
        "get_user_model_context",
        fake_get_user_model_context,
    )


def test_authenticated_user_can_submit_research(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    created = {}

    async def fake_create_research_conversation(
        pool,
        conversation_id,
        owner_id,
        title,
    ):
        created["conversation_id"] = conversation_id
        created["conversation_user_id"] = owner_id
        created["title"] = title

    async def fake_create_research_job(
        pool,
        job_id,
        payload,
        owner_id,
        conversation_id=None,
    ):
        created["job_id"] = job_id
        created["payload"] = payload
        created["user_id"] = owner_id
        created["job_conversation_id"] = conversation_id

    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fake_create_research_conversation,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fake_create_research_job,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={"question": "Summarize sales trends."},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202, response.text

    response_data = response.json()

    assert created["user_id"] == user_id
    assert created["conversation_user_id"] == user_id
    assert created["payload"]["question"] == "Summarize sales trends."
    assert created["payload"]["product_limit"] == 10
    assert created["payload"]["model_provider"] == "ollama"
    assert created["payload"]["model_id"] == "qwen3.5:9b"

    assert created["conversation_id"] == created["job_conversation_id"]
    assert str(created["job_id"]) == response_data["job_id"]
    assert str(created["conversation_id"]) == response_data["conversation_id"]
    assert created["title"] == "Sales trends"

def test_authenticated_user_can_retrieve_completed_research_with_uploaded_dataset_analytics(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    """Completed research returns uploaded dataset analytics without private context."""

    user_id, _ = authenticated_session
    job_id = uuid4()
    dataset_id = uuid4()
    private_path = "/private/datasets/private_sales.csv"

    result = {
        "report": (
            "# Market Intelligence Research Report\n\n"
            "## Uploaded dataset analytics\n\n"
            "| Region | Total Sales |\n"
            "|---|---:|\n"
            "| North | 15.75 |"
        ),
        "uploaded_dataset_analytics_plan": {
            "group_by": ["region"],
            "aggregations": [
                {
                    "name": "total_sales",
                    "operation": "sum",
                    "column": "sales_amount",
                }
            ],
            "limit": 100,
            "rationale": "Compare total sales by region.",
        },
        "uploaded_dataset_analytics": {
            "status": "completed",
            "source_rows": 3,
            "matched_rows": 3,
            "group_count": 2,
            "returned_group_count": 2,
            "results": [
                {
                    "region": "North",
                    "total_sales": "15.75",
                },
                {
                    "region": "South",
                    "total_sales": "7.25",
                },
            ],
        },
        "uploaded_dataset_analytics_status": "completed",
        "errors": [],
    }

    async def fake_get_job(pool, requested_job_id, owner_id):
        assert requested_job_id == job_id
        assert owner_id == user_id

        return {
            "job_id": job_id,
            "question": "Compare total sales by region.",
            "status": "completed",
            "created_at": datetime.now(UTC),
            "started_at": datetime.now(UTC),
            "completed_at": datetime.now(UTC),
            "result": result,
            "error": None,
        }

    monkeypatch.setattr(
        research_endpoint,
        "get_research_job_for_user",
        fake_get_job,
    )

    response = client.get(
        f"/api/v1/research/jobs/{job_id}",
    )

    assert response.status_code == 200, response.text

    response_data = response.json()

    assert response_data["job_id"] == str(job_id)
    assert response_data["status"] == "completed"

    returned_result = response_data["result"]

    assert returned_result["report"] == result["report"]

    assert (
        returned_result["uploaded_dataset_analytics_plan"]
        == result["uploaded_dataset_analytics_plan"]
    )

    assert (
        returned_result["uploaded_dataset_analytics"]
        == result["uploaded_dataset_analytics"]
    )

    assert (
        returned_result["uploaded_dataset_analytics_status"]
        == "completed"
    )

    # Private execution context must never appear in the API response.
    assert str(dataset_id) not in response.text
    assert private_path not in response.text

def test_sse_resumes_after_last_event_id_and_recovers_completion(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    """Replay events after the browser cursor and recover terminal state."""

    user_id, _ = authenticated_session
    job_id = uuid4()
    stream = event_stream_key(job_id)

    cursor = "1700000000000-0"
    next_event_id = "1700000001000-0"

    job = {
        "job_id": job_id,
        "status": "completed",
        "result": {"report": "Persisted research report."},
        "error": None,
    }

    xread_cursors = []

    async def fake_get_job(pool, requested_job_id, owner_id):
        assert requested_job_id == job_id
        assert owner_id == user_id
        return job

    class FakeRedis:
        async def xread(self, streams, count, block):
            xread_cursors.append(streams[stream])

            if len(xread_cursors) == 1:
                return [
                    (
                        stream,
                        [
                            (
                                next_event_id,
                                {
                                    "event": "progress",
                                    "data": json.dumps(
                                        {
                                            "stage": "analysis",
                                            "message": "Analysis completed.",
                                        }
                                    ),
                                },
                            )
                        ],
                    )
                ]

            return []

    monkeypatch.setattr(
        research_endpoint,
        "get_research_job_for_user",
        fake_get_job,
    )
    monkeypatch.setattr(
        app.state,
        "redis",
        FakeRedis(),
        raising=False,
    )

    response = client.get(
        f"/api/v1/research/jobs/{job_id}/events",
        headers={"Last-Event-ID": cursor},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    assert xread_cursors == [
        cursor,
        next_event_id,
    ]

    assert "event: progress" in response.text
    assert "event: completed" in response.text
    assert '"recovered": true' in response.text


def test_sse_recovers_failed_job_when_redis_has_no_events(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    """A failed PostgreSQL job must emit a terminal SSE event."""

    user_id, _ = authenticated_session
    job_id = uuid4()

    async def fake_get_job(pool, requested_job_id, owner_id):
        assert requested_job_id == job_id
        assert owner_id == user_id

        return {
            "job_id": job_id,
            "status": "failed",
            "result": None,
            "error": "Provider unavailable.",
        }

    class FakeRedis:
        async def xread(self, streams, count, block):
            return []

    monkeypatch.setattr(
        research_endpoint,
        "get_research_job_for_user",
        fake_get_job,
    )
    monkeypatch.setattr(
        app.state,
        "redis",
        FakeRedis(),
        raising=False,
    )

    response = client.get(
        f"/api/v1/research/jobs/{job_id}/events",
    )

    assert response.status_code == 200
    assert "event: failed" in response.text
    assert "Provider unavailable." in response.text
    assert '"recovered": true' in response.text


def test_sse_rejects_invalid_last_event_id(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    """An invalid Redis stream cursor must be rejected."""

    user_id, _ = authenticated_session
    job_id = uuid4()

    async def fake_get_job(pool, requested_job_id, owner_id):
        return {
            "job_id": job_id,
            "status": "running",
            "result": None,
            "error": None,
        }

    monkeypatch.setattr(
        research_endpoint,
        "get_research_job_for_user",
        fake_get_job,
    )

    response = client.get(
        f"/api/v1/research/jobs/{job_id}/events",
        headers={"Last-Event-ID": "invalid-cursor"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid Last-Event-ID header."


def test_authenticated_user_can_cancel_research(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    job_id = uuid4()
    published_events = []

    async def fake_cancel(pool, requested_job_id, owner_id):
        assert requested_job_id == job_id
        assert owner_id == user_id
        return "cancelled", True

    async def fake_publish(redis, requested_job_id, event, data):
        published_events.append((event, data))

    monkeypatch.setattr(
        research_endpoint,
        "cancel_research_job_for_user",
        fake_cancel,
    )

    monkeypatch.setattr(
        research_endpoint,
        "publish_job_event",
        fake_publish,
    )

    monkeypatch.setattr(
        app.state,
        "redis",
        object(),
        raising=False,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        f"/api/v1/research/jobs/{job_id}/cancel",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["job_id"] == str(job_id)
    assert data["status"] == "cancelled"
    assert data["cancellation_requested"] is True

    assert len(published_events) == 1
    assert published_events[0][0] == "cancelled"


def test_sse_recovers_cancelled_job(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, _ = authenticated_session
    job_id = uuid4()

    async def fake_get_job(pool, requested_job_id, owner_id):
        assert requested_job_id == job_id
        assert owner_id == user_id

        return {
            "job_id": job_id,
            "status": "cancelled",
            "result": None,
            "error": "Cancelled by user.",
        }

    class FakeRedis:
        async def xread(self, streams, count, block):
            return []

    monkeypatch.setattr(
        research_endpoint,
        "get_research_job_for_user",
        fake_get_job,
    )

    monkeypatch.setattr(
        app.state,
        "redis",
        FakeRedis(),
        raising=False,
    )

    response = client.get(
        f"/api/v1/research/jobs/{job_id}/events",
    )

    assert response.status_code == 200
    assert "event: cancelled" in response.text
    assert "Research was cancelled." in response.text
    assert '"recovered": true' in response.text


@pytest.mark.parametrize(
    ("question", "explicit_limit", "expected_limit"),
    [
        ("Find the top 200 products.", None, 200),
        ("Summarize sales trends.", 250, 250),
    ],
)
def test_submit_research_resolves_product_limit(
    client: TestClient,
    authenticated_session,
    monkeypatch,
    question,
    explicit_limit,
    expected_limit,
):
    _, csrf_token = authenticated_session
    created = {}

    async def fake_create_research_conversation(
        pool,
        conversation_id,
        owner_id,
        title,
    ):
        return None

    async def fake_create_research_job(
        pool,
        job_id,
        payload,
        owner_id,
        conversation_id=None,
    ):
        created["payload"] = payload

    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fake_create_research_conversation,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fake_create_research_job,
    )

    request_payload = {"question": question}

    if explicit_limit is not None:
        request_payload["product_limit"] = explicit_limit

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json=request_payload,
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202, (
        f"Expected 202, received {response.status_code}: {response.text}"
    )
    assert created["payload"]["product_limit"] == expected_limit


def test_submit_research_rejects_product_limit_above_configured_maximum(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session

    monkeypatch.setattr(
        app.state.settings,
        "analytics_max_result_rows",
        100,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={"question": "Find the top 101 products."},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422
    assert "100" in response.json()["detail"]


def test_revise_research_forwards_resolved_product_limit(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session

    original_job_id = uuid4()
    conversation_id = uuid4()
    turn_id = uuid4()
    captured = {}

    async def fake_create_research_job_revision(**kwargs):
        captured.update(kwargs)
        return conversation_id, turn_id, 2

    monkeypatch.setattr(
        research_endpoint,
        "create_research_job_revision",
        fake_create_research_job_revision,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        f"/api/v1/research/jobs/{original_job_id}/revise",
        json={"question": "Find the top 200 products."},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202
    assert captured["original_job_id"] == original_job_id
    assert captured["question"] == "Find the top 200 products."
    assert captured["product_limit"] == 200
    assert captured["user_id"] is not None


def test_authenticated_user_can_rename_conversation(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    conversation_id = uuid4()
    captured = {}

    now = datetime.now(UTC)

    async def fake_rename(pool, requested_id, user_id, title):
        captured["conversation_id"] = requested_id
        captured["user_id"] = user_id
        captured["title"] = title

        return {
            "id": conversation_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
            "job_count": 0,
            "last_message_at": None,
        }

    monkeypatch.setattr(
        conversations_endpoint,
        "rename_research_conversation",
        fake_rename,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        json={"title": "  Quarterly   Sales Analysis  "},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Quarterly Sales Analysis"
    assert captured["conversation_id"] == conversation_id
    assert captured["user_id"] is not None
    assert captured["title"] == "Quarterly Sales Analysis"


def test_renaming_nonexistent_conversation_returns_404(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session

    async def fake_rename(*args, **kwargs):
        return None

    monkeypatch.setattr(
        conversations_endpoint,
        "rename_research_conversation",
        fake_rename,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.patch(
        f"/api/v1/conversations/{uuid4()}",
        json={"title": "Updated Title"},
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404


def test_authenticated_user_can_delete_conversation(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    conversation_id = uuid4()
    captured = {}

    async def fake_delete(pool, requested_id, user_id):
        captured["conversation_id"] = requested_id
        captured["user_id"] = user_id
        return []

    monkeypatch.setattr(
        conversations_endpoint,
        "delete_research_conversation",
        fake_delete,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.delete(
        f"/api/v1/conversations/{conversation_id}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 204
    assert captured["conversation_id"] == conversation_id
    assert captured["user_id"] is not None


def test_deleting_nonexistent_conversation_returns_404(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session

    async def fake_delete(*args, **kwargs):
        return None

    monkeypatch.setattr(
        conversations_endpoint,
        "delete_research_conversation",
        fake_delete,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.delete(
        f"/api/v1/conversations/{uuid4()}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404


def test_deleting_conversation_with_running_jobs_returns_409(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session

    async def fake_delete(*args, **kwargs):
        raise conversations_endpoint.ConversationHasRunningJobsError(
            "This conversation contains research that is still running."
        )

    monkeypatch.setattr(
        conversations_endpoint,
        "delete_research_conversation",
        fake_delete,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.delete(
        f"/api/v1/conversations/{uuid4()}",
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 409


def test_authenticated_user_can_submit_research_with_owned_dataset(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    dataset_id = uuid4()
    created = {}

    async def fake_get_dataset(pool, requested_dataset_id, owner_id):
        assert requested_dataset_id == dataset_id
        assert owner_id == user_id

        return {
            "id": dataset_id,
            "user_id": user_id,
            "status": "ready",
        }

    async def fake_create_conversation(
        pool,
        conversation_id,
        owner_id,
        title,
    ):
        created["conversation_id"] = conversation_id

    async def fake_create_job(
        pool,
        job_id,
        payload,
        owner_id,
        conversation_id=None,
    ):
        created["payload"] = payload
        created["user_id"] = owner_id

    monkeypatch.setattr(
        research_endpoint,
        "get_ready_dataset_for_user",
        fake_get_dataset,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fake_create_conversation,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fake_create_job,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyse monthly sales trends.",
            "dataset_id": str(dataset_id),
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202, response.text
    assert created["user_id"] == user_id
    assert created["payload"]["question"] == "Analyse monthly sales trends."
    assert created["payload"]["dataset_id"] == str(dataset_id)


def test_research_rejects_unavailable_dataset_without_creating_job(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    dataset_id = uuid4()
    lookup_called = False

    async def fake_get_dataset(pool, requested_dataset_id, owner_id):
        nonlocal lookup_called

        lookup_called = True

        assert requested_dataset_id == dataset_id
        assert owner_id == user_id

        return None

    async def unexpected_create(*args, **kwargs):
        raise AssertionError("Research conversation or job must not be created.")

    monkeypatch.setattr(
        research_endpoint,
        "get_ready_dataset_for_user",
        fake_get_dataset,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        unexpected_create,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        unexpected_create,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyse monthly sales trends.",
            "dataset_id": str(dataset_id),
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Dataset not found."
    assert lookup_called is True

def test_authenticated_user_can_submit_research_with_owned_reference_images(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    image_ids = [uuid4(), uuid4()]
    created = {}

    async def fake_get_reference_images(pool, requested_ids, owner_id):
        assert requested_ids == image_ids
        assert owner_id == user_id

        return [
            {"id": image_id, "user_id": user_id}
            for image_id in image_ids
        ]

    async def fake_create_conversation(
        pool,
        conversation_id,
        owner_id,
        title,
    ):
        created["conversation_id"] = conversation_id
        created["owner_id"] = owner_id

    async def fake_create_job(
        pool,
        job_id,
        payload,
        owner_id,
        conversation_id=None,
    ):
        created["payload"] = payload
        created["owner_id"] = owner_id

    monkeypatch.setattr(
        research_endpoint,
        "get_reference_images_for_user",
        fake_get_reference_images,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fake_create_conversation,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fake_create_job,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Create a dashboard using these visual references.",
            "reference_image_ids": [str(image_id) for image_id in image_ids],
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202, response.text
    assert created["owner_id"] == user_id
    assert created["payload"]["reference_image_ids"] == [
        str(image_id) for image_id in image_ids
    ]
    assert created["payload"]["question"] == (
        "Create a dashboard using these visual references."
    )

def test_research_rejects_reference_images_not_owned_by_user(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    image_id = uuid4()
    lookup_called = False

    async def fake_get_reference_images(pool, requested_ids, owner_id):
        nonlocal lookup_called

        lookup_called = True

        assert requested_ids == [image_id]
        assert owner_id == user_id

        # Simulate an image that is missing or belongs to another user.
        return []

    async def unexpected_create(*args, **kwargs):
        raise AssertionError(
            "Research conversation or job must not be created."
        )

    monkeypatch.setattr(
        research_endpoint,
        "get_reference_images_for_user",
        fake_get_reference_images,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        unexpected_create,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        unexpected_create,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Create a dashboard.",
            "reference_image_ids": [str(image_id)],
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "One or more reference images were not found."
    )
    assert lookup_called is True

def test_research_rejects_more_than_five_reference_images(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    lookup_called = False

    async def fake_get_reference_images(*args, **kwargs):
        nonlocal lookup_called
        lookup_called = True
        return []

    monkeypatch.setattr(
        research_endpoint,
        "get_reference_images_for_user",
        fake_get_reference_images,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Create a dashboard.",
            "reference_image_ids": [
                str(uuid4()) for _ in range(6)
            ],
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422
    assert lookup_called is False
def test_research_rejects_duplicate_reference_image_ids(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    image_id = uuid4()
    lookup_called = False

    async def fake_get_reference_images(*args, **kwargs):
        nonlocal lookup_called
        lookup_called = True
        return []

    monkeypatch.setattr(
        research_endpoint,
        "get_reference_images_for_user",
        fake_get_reference_images,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Create a dashboard.",
            "reference_image_ids": [
                str(image_id),
                str(image_id),
            ],
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422
    assert lookup_called is False



def test_submit_research_persists_explicit_model_selection(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    user_id, csrf_token = authenticated_session
    mock_personal_groq_key(monkeypatch)
    created = {}

    async def fake_validate(settings, provider, model_id, *, requires_vision=False):
        created["validated_selection"] = (provider, model_id, requires_vision)

    async def fake_create_conversation(
        pool, conversation_id, owner_id, title
    ):
        created["conversation_id"] = conversation_id

    async def fake_create_job(
        pool, job_id, payload, owner_id, conversation_id=None
    ):
        created["payload"] = payload
        created["user_id"] = owner_id

    monkeypatch.setattr(
        research_endpoint,
        "validate_research_model_selection",
        fake_validate,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fake_create_conversation,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fake_create_job,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyze recent market trends.",
            "model_provider": "groq",
            "model_id": "qwen/qwen3.8-27b",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 202, response.text
    assert created["user_id"] == user_id
    assert created["validated_selection"] == (
        "groq",
        "qwen/qwen3.8-27b",
        False,
    )
    assert created["payload"]["model_provider"] == "groq"
    assert created["payload"]["model_id"] == "qwen/qwen3.8-27b"


def test_submit_research_rejects_invalid_model_before_persistence(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    mock_personal_groq_key(monkeypatch)
    persistence_calls = []

    async def fake_validate(settings, provider, model_id, *, requires_vision=False):
        raise research_endpoint.InvalidResearchModelError(
            "The selected model is not available from this provider."
        )

    async def fail_if_called(*args, **kwargs):
        persistence_calls.append(True)
        raise AssertionError("Persistence must not run for an invalid model.")

    monkeypatch.setattr(
        research_endpoint,
        "validate_research_model_selection",
        fake_validate,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fail_if_called,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fail_if_called,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyze recent market trends.",
            "model_provider": "groq",
            "model_id": "unknown-model",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422
    assert "not available" in response.json()["detail"]
    assert persistence_calls == []


def test_submit_research_returns_503_when_model_provider_is_unavailable(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    mock_personal_groq_key(monkeypatch)
    persistence_calls = []

    async def fake_validate(settings, provider, model_id, *, requires_vision=False):
        raise research_endpoint.ModelProviderUnavailableError(
            "Unable to retrieve models from Groq."
        )

    async def fail_if_called(*args, **kwargs):
        persistence_calls.append(True)
        raise AssertionError("Persistence must not run when provider is unavailable.")

    monkeypatch.setattr(
        research_endpoint,
        "validate_research_model_selection",
        fake_validate,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_conversation",
        fail_if_called,
    )
    monkeypatch.setattr(
        research_endpoint,
        "create_research_job",
        fail_if_called,
    )

    client.cookies.set("mi_csrf", csrf_token)

    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyze recent market trends.",
            "model_provider": "groq",
            "model_id": "qwen/qwen3.8-27b",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 503
    assert "Unable to retrieve models" in response.json()["detail"]
    assert persistence_calls == []


def test_explicit_groq_selection_requires_personal_key(
    client: TestClient,
    authenticated_session,
    monkeypatch,
):
    _, csrf_token = authenticated_session
    persistence_calls = []

    async def fail_if_called(*args, **kwargs):
        persistence_calls.append(True)
        raise AssertionError("Research must not be persisted without a personal Groq key.")

    monkeypatch.setattr(research_endpoint, "create_research_conversation", fail_if_called)
    monkeypatch.setattr(research_endpoint, "create_research_job", fail_if_called)

    client.cookies.set("mi_csrf", csrf_token)
    response = client.post(
        "/api/v1/research/jobs",
        json={
            "question": "Analyze market trends.",
            "model_provider": "groq",
            "model_id": "qwen/qwen3.8-27b",
        },
        headers={"X-CSRF-Token": csrf_token},
    )

    assert response.status_code == 422
    assert "Add your own Groq API key" in response.json()["detail"]
    assert persistence_calls == []
