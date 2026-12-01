from uuid import uuid4

from market_intelligence.services.conversation_memory import build_conversation_memory


def _job(question, summary, *, status="completed"):
    return {
        "job_id": str(uuid4()),
        "status": status,
        "question": question,
        "result": {"analyst_findings": {"executive_summary": summary}},
    }


def test_memory_includes_only_recent_completed_summaries():
    jobs = [
        _job("old question", "old summary"),
        _job("pending question", "not ready", status="running"),
        _job("recent question", "recent summary"),
    ]
    memory = build_conversation_memory(jobs)
    assert memory == [
        {"question": "old question", "summary": "old summary"},
        {"question": "recent question", "summary": "recent summary"},
    ]


def test_memory_excludes_current_job_and_obeys_bounds():
    current = _job("current", "must not be included")
    old = _job("past", "past summary")
    memory = build_conversation_memory([old, current], current_job_id=current["job_id"], max_turns=1)
    assert memory == [{"question": "past", "summary": "past summary"}]


def test_memory_does_not_forward_raw_result_blobs():
    job = {"status": "completed", "question": "query", "result": "{not json"}
    assert build_conversation_memory([job]) == []
