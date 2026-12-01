from market_intelligence.evaluation.metrics import (
    citation_validity,
    evaluate_case,
    retrieval_precision_recall,
)


def test_retrieval_metrics():
    scores = retrieval_precision_recall(["a", "b"], ["a", "c"])
    assert scores == {"precision": 0.5, "recall": 0.5, "f1": 0.5}


def test_citation_validity_flags_unknown_sources():
    scores = citation_validity(["a", "invalid"], ["a"])
    assert scores["invalid_count"] == 1
    assert scores["validity"] == 0.5


def test_evaluation_case_passes_only_with_valid_citations_and_expected_crag_status():
    case = {"id": "sample", "relevant_evidence_ids": ["a"], "accepted_crag_statuses": ["sufficient"]}
    result = {"retrieved_evidence_ids": ["a"], "cited_evidence_ids": ["a"], "available_evidence_ids": ["a"], "crag_status": "sufficient"}
    scores = evaluate_case(case, result)
    assert scores["retrieval_passed"] is True
    assert scores["passed"] is True


def test_evaluation_case_fails_when_retrieval_threshold_is_not_met():
    case = {"id": "weak-retrieval", "relevant_evidence_ids": ["a", "b"], "minimum_retrieval_f1": 0.8}
    result = {
        "retrieved_evidence_ids": ["a"],
        "cited_evidence_ids": ["a"],
        "available_evidence_ids": ["a"],
        "crag_status": "sufficient",
    }
    scores = evaluate_case(case, result)
    assert scores["retrieval_passed"] is False
    assert scores["passed"] is False
