"""Bounded, user-scoped conversational context built from saved research turns."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID

MAX_MEMORY_TURNS = 4
MAX_MEMORY_CHARS = 4_800
MAX_TURN_SUMMARY_CHARS = 900


def build_conversation_memory(
    jobs: Iterable[Mapping[str, Any]],
    *,
    current_job_id: UUID | str | None = None,
    max_turns: int = MAX_MEMORY_TURNS,
    max_chars: int = MAX_MEMORY_CHARS,
) -> list[dict[str, str]]:
    """Return recent completed question/answer summaries, newest last.

    The caller must fetch ``jobs`` using the conversation's authenticated
    user ID. Only completed jobs are considered and the current job is
    excluded. Full results, raw records, file paths and errors are never
    forwarded to an LLM as memory.
    """

    if max_turns < 0 or max_chars < 0:
        raise ValueError("Memory limits cannot be negative.")
    current_id = str(current_job_id) if current_job_id is not None else None
    selected: list[dict[str, str]] = []
    used_chars = 0

    for job in reversed(list(jobs)):
        if current_id and str(job.get("job_id")) == current_id:
            continue
        if str(job.get("status") or "").casefold() != "completed":
            continue

        question = _clean(job.get("question"), 320)
        result = job.get("result")
        if isinstance(result, str):
            # Do not parse or forward serialized result blobs. Repository
            # callers normally materialize JSON; malformed data is ignored.
            continue
        if not isinstance(result, Mapping):
            continue

        findings = result.get("analyst_findings")
        summary = ""
        if isinstance(findings, Mapping):
            summary = _clean(findings.get("executive_summary"), MAX_TURN_SUMMARY_CHARS)
        if not summary:
            report = result.get("report")
            summary = _clean(report, MAX_TURN_SUMMARY_CHARS)
        if not question or not summary:
            continue

        turn = {"question": question, "summary": summary}
        turn_chars = len(question) + len(summary)
        if used_chars + turn_chars > max_chars:
            break
        selected.append(turn)
        used_chars += turn_chars

    selected.reverse()
    return selected[-max_turns:] if max_turns else []


def _clean(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]
