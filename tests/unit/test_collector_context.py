from market_intelligence.orchestration.collector import (
    _compact_evidence,
    _select_objective_external_evidence,
)


def fred_record(evidence_id: str, series_id: str) -> dict:
    return {
        "evidence_id": evidence_id,
        "provider": "FRED",
        "evidence_type": "economic_series",
        "title": series_id,
        "publisher": "Federal Reserve Bank of St. Louis",
        "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
        "observation_start": "2010-01-01",
        "observation_end": "2010-01-01",
        "excerpt": "FRED observation",
        "data": {
            "series_id": series_id,
            "observation_date": "2010-01-01",
            "value": "100",
            "units": "Index",
            "raw_observations": [{"large": "unnecessary"}],
        },
    }


def gnews_record(evidence_id: str) -> dict:
    return {
        "evidence_id": evidence_id,
        "provider": "GNews",
        "evidence_type": "news_article",
        "title": "Retail market outlook",
        "publisher": "Example News",
        "source_url": "https://example.com/news",
        "published_at": "2026-11-28T10:00:00+00:00",
        "excerpt": "Retail market developments",
    }


def test_compact_evidence_reduces_fred_data_without_losing_citation():
    result = _compact_evidence(
        {
            "internal_data": {},
            "external_evidence": [fred_record("ev_fred_001", "CPIAUCSL")],
        }
    )

    evidence = result["external_evidence"][0]

    assert evidence["evidence_id"] == "ev_fred_001"
    assert evidence["source_url"].endswith("/CPIAUCSL")
    assert evidence["data"] == {
        "series_id": "CPIAUCSL",
        "observation_date": "2010-01-01",
        "value": "100",
        "units": "Index",
    }
    assert "raw_observations" not in evidence["data"]


def test_macro_objective_excludes_unrelated_news_and_keeps_requested_series():
    records = [
        fred_record("ev_retail", "RSAFS"),
        fred_record("ev_cpi", "CPIAUCSL"),
        fred_record("ev_gdp", "GDP"),
        fred_record("ev_unrate", "UNRATE"),
        gnews_record("ev_news"),
    ]

    selected = _select_objective_external_evidence(
        "Pull relevant FRED macroeconomic indicators including retail sales, "
        "CPI, GDP and unemployment.",
        records,
    )

    assert {record["evidence_id"] for record in selected} == {
        "ev_retail",
        "ev_cpi",
        "ev_gdp",
        "ev_unrate",
    }


def test_specific_fred_objective_selects_matching_series():
    records = [
        fred_record("ev_cpi", "CPIAUCSL"),
        fred_record("ev_gdp", "GDP"),
        fred_record("ev_unrate", "UNRATE"),
    ]

    selected = _select_objective_external_evidence(
        "Analyze CPI inflation trends.",
        records,
    )

    assert [record["evidence_id"] for record in selected] == ["ev_cpi"]


def test_news_objective_excludes_fred_observations():
    records = [
        fred_record("ev_cpi", "CPIAUCSL"),
        gnews_record("ev_news"),
    ]

    selected = _select_objective_external_evidence(
        "Review recent business news and market outlook.",
        records,
    )

    assert [record["evidence_id"] for record in selected] == ["ev_news"]


def test_compact_evidence_keeps_four_evenly_spaced_fred_observations():
    records = [
        fred_record(f"ev_fred_{index}", "CPIAUCSL")
        for index in range(9)
    ]

    result = _compact_evidence({"external_evidence": records})

    selected = result["external_evidence"]

    assert len(selected) == 4
    assert [record["evidence_id"] for record in selected] == [
        "ev_fred_0",
        "ev_fred_3",
        "ev_fred_5",
        "ev_fred_8",
    ]
