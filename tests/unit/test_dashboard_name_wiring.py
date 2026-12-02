from pathlib import Path
from uuid import uuid4

import pytest

from market_intelligence.core.config import Settings
from market_intelligence.services.dataset_analytics_context import UploadedDatasetContext
from market_intelligence.workers import research_worker


class _FakeMCPBridge:
    async def __aenter__(self):
        self.tools = []
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class _FakeGraph:
    async def astream(self, graph_input, *, stream_mode):
        assert graph_input["task_mode"] == "dashboard"
        assert stream_mode == "values"
        yield {
            "supervisor_decision": {},
            "internal_data": {},
            "quantitative_analysis": {"status": "validated"},
        }


@pytest.mark.asyncio
async def test_dashboard_worker_passes_original_filename_to_snapshot_builder(
    monkeypatch,
):
    captured = {}

    async def no_op_publish(*args, **kwargs):
        return None

    def fake_build_dashboard_snapshot(question, result, *, dataset_name=None):
        captured["question"] = question
        captured["dataset_name"] = dataset_name
        return {"title": f"{dataset_name} Dashboard"}

    monkeypatch.setattr(research_worker, "MCPToolBridge", _FakeMCPBridge)
    monkeypatch.setattr(
        research_worker,
        "build_research_graph",
        lambda *args, **kwargs: _FakeGraph(),
    )
    monkeypatch.setattr(
        research_worker,
        "build_research_visualizations",
        lambda *args, **kwargs: {"charts": [], "warnings": []},
    )
    monkeypatch.setattr(
        research_worker,
        "build_dashboard_snapshot",
        fake_build_dashboard_snapshot,
    )
    monkeypatch.setattr(
        research_worker,
        "publish_event_best_effort",
        no_op_publish,
    )

    dataset_context = UploadedDatasetContext(
        dataset_id=uuid4(),
        dataset_name="Sales Performance",
        file_path=Path("/tmp/sample_dataset.csv"),
        file_format="csv",
        row_count=100,
        column_count=8,
        columns=(),
        original_filename="sample_dataset.csv",
    )

    result = await research_worker.execute_research_graph(
        job_id=uuid4(),
        payload={
            "question": "Generate a dashboard for the selected file.",
            "task_mode": "dashboard",
        },
        settings=Settings(),
        redis=object(),
        uploaded_dataset_context=dataset_context,
    )

    assert captured["dataset_name"] == "sample_dataset.csv"
    assert result["dashboard"]["title"] == "sample_dataset.csv Dashboard"
