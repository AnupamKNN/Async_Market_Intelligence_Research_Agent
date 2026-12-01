"""Dependency-free metrics for validating retrieved evidence and agent outputs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def retrieval_precision_recall(
    retrieved_ids: Sequence[str],
    relevant_ids: Sequence[str],
) -> dict[str, float]:
    """Calculate evidence retrieval precision/recall from a labelled example."""

    retrieved = set(retrieved_ids)
    relevant = set(relevant_ids)
    if not retrieved and not relevant:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    true_positives = len(retrieved & relevant)
    precision = true_positives / len(retrieved) if retrieved else 0.0
    recall = true_positives / len(relevant) if relevant else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def citation_validity(
    cited_ids: Sequence[str],
    available_ids: Sequence[str],
) -> dict[str, float | int]:
    """Measure whether every cited source ID exists in the evidence catalogue."""

    available = set(available_ids)
    cited = list(cited_ids)
    valid_count = sum(identifier in available for identifier in cited)
    return {
        "valid_count": valid_count,
        "invalid_count": len(cited) - valid_count,
        "validity": round(valid_count / len(cited), 4) if cited else 1.0,
    }


def evaluate_case(
    case: Mapping[str, Any],
    result: Mapping[str, Any],
) -> dict[str, Any]:
    """Score one golden example without calling an LLM or external service."""

    retrieved = [str(value) for value in result.get("retrieved_evidence_ids", [])]
    cited = [str(value) for value in result.get("cited_evidence_ids", [])]
    relevant = [str(value) for value in case.get("relevant_evidence_ids", [])]
    available = [str(value) for value in result.get("available_evidence_ids", [])]
    retrieval = retrieval_precision_recall(retrieved, relevant)
    citation = citation_validity(cited, available)
    quality_status = str(result.get("crag_status") or "unknown")
    accepted_statuses = set(case.get("accepted_crag_statuses", []))
    status_passed = not accepted_statuses or quality_status in accepted_statuses
    minimum_retrieval_f1 = float(case.get("minimum_retrieval_f1", 0.0))
    retrieval_passed = retrieval["f1"] >= minimum_retrieval_f1

    return {
        "case_id": str(case.get("id") or "unnamed"),
        "retrieval": retrieval,
        "citation": citation,
        "crag_status": quality_status,
        "crag_status_passed": status_passed,
        "retrieval_passed": retrieval_passed,
        "passed": citation["invalid_count"] == 0 and status_passed and retrieval_passed,
    }
